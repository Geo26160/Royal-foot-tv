"""Sources de données publiques : openfootball (CC0) et football-data.org (clé personnelle)."""
from __future__ import annotations

import logging
import re
import time
import unicodedata
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import aiohttp

from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.util import dt as dt_util

from .photos import identify
from . import highlightly as hl
from . import corrections
from . import logos
from . import schedule
from . import openligadb, registry, stadiums as known_stadiums, uefa, wikidata
from .stats import Collector

_LOGGER = logging.getLogger(__name__)

OPENFOOTBALL = "https://raw.githubusercontent.com/openfootball/football.json/master/{season}/{code}.json"
FOOTBALL_DATA = "https://api.football-data.org/v4/competitions/{code}/matches"

# compétition : (code openfootball, code football-data.org, fuseau des horaires openfootball)
COMPETITIONS = {
    "ligue1": ("fr.1", "FL1", "Europe/Paris"),
    "premier_league": ("en.1", "PL", "Europe/London"),
    "laliga": ("es.1", "PD", "Europe/Madrid"),
    "bundesliga": ("de.1", "BL1", "Europe/Berlin"),
    "serie_a": ("it.1", "SA", "Europe/Rome"),
    "liga_portugal": ("pt.1", "PPL", "Europe/Lisbon"),
    "uefa_cl": (None, "CL", "Europe/Paris"),
}

PLACEHOLDER_LOGO = (
    "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24'%3E"
    "%3Ccircle cx='12' cy='12' r='10' fill='%23888'/%3E%3C/svg%3E"
)

_STAGES = {
    "LEAGUE_STAGE": "league stage", "REGULAR_SEASON": "regular season",
    "PLAYOFFS": "playoff", "LAST_16": "round of 16", "QUARTER_FINALS": "quarter",
    "SEMI_FINALS": "semi", "FINAL": "final",
}
# Cache partagé entre les entrées (ménage la limite de 10 appels/min)
_CACHE: dict[str, tuple[float, object]] = {}


def _plain(text: str) -> str:
    text = unicodedata.normalize("NFD", text.lower()).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def club(raw: str) -> dict:
    """Équipe avec un nom et un identifiant identiques quelle que soit la source."""
    name = registry.canonical(raw)
    if not name:
        name = re.sub(r"^(FC|AFC) | (FC|CF|AFC)$", "", raw).strip()
    return {"id": _plain(name).replace(" ", "-"), "displayName": name, "logo": PLACEHOLDER_LOGO}


def _event(date, home, away, goals, pens, matchday, stage, season, finished) -> dict:
    h, a = club(home), club(away)
    status = {"type": {"state": "post" if finished else "pre", "completed": finished,
                       "description": "Terminé" if finished else "À venir"}}
    sides = []
    for i, (side, team) in enumerate((("home", h), ("away", a))):
        comp = {"homeAway": side, "team": team}
        if finished and goals:
            comp["score"] = str(goals[i])
        if pens:
            comp["shootoutScore"] = pens[i]
        sides.append(comp)
    stamp = date.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
    return {
        "id": f"{season}-{stamp[:10]}-{h['id']}-{a['id']}",
        "date": stamp,
        "status": status,
        "season": {"year": season, "slug": stage},
        "week": {"number": matchday},
        "competitions": [{"competitors": sides, "status": status, "venue": {}}],
    }


def standings(events: list[dict]) -> dict:
    """Classement calculé (3/1/0, différence de buts, buts marqués ; sans pénalités)."""
    table: dict[str, dict] = {}
    for e in events:
        if not any(k in e["season"]["slug"] for k in ("regular", "league")):
            continue
        sides = e["competitions"][0]["competitors"]
        for me, other in (sides, sides[::-1]):
            row = table.setdefault(me["team"]["id"], {
                "team": me["team"], "points": 0, "gamesPlayed": 0, "wins": 0, "ties": 0,
                "losses": 0, "pointsFor": 0, "pointsAgainst": 0,
            })
            if "score" not in me or "score" not in other:
                continue
            f, a = int(me["score"]), int(other["score"])
            row["gamesPlayed"] += 1
            row["pointsFor"] += f
            row["pointsAgainst"] += a
            row["wins" if f > a else "losses" if f < a else "ties"] += 1
            row["points"] += 3 if f > a else 1 if f == a else 0
    rows = sorted(table.values(), key=lambda r: (
        -r["points"], r["pointsAgainst"] - r["pointsFor"], -r["pointsFor"], r["team"]["displayName"]))
    entries = []
    for rank, row in enumerate(rows, 1):
        team = row.pop("team")
        row["pointDifferential"] = row["pointsFor"] - row["pointsAgainst"]
        row["rank"] = rank
        entries.append({"team": team, "stats": [{"name": k, "value": v} for k, v in row.items()]})
    return {"children": [{"standings": {"entries": entries}}]} if entries else {}


def _top(rows: list[dict]) -> dict:
    def best(key):
        ranked = sorted((r for r in rows if r[key]), key=lambda r: (-r[key], r["name"]))[:10]
        return [{**r, "rank": i, "value": r[key]} for i, r in enumerate(ranked, 1)]
    return {"scorers": best("goals"), "assisters": best("assists")}


class PublicSource:
    def __init__(self, hass, league_id: str, api_key: str = "", hl_key: str = "") -> None:
        self.hass = hass
        self.league_id = league_id
        self.api_key = api_key
        self.hl = hl.client(hass, hl_key) if hl_key else None

    async def _json(self, url: str, ttl: int, **kwargs):
        key = f"{url}|{kwargs.get('params')}"
        hit = _CACHE.get(key)
        if hit and time.monotonic() - hit[0] < ttl:
            return hit[1]
        session = async_get_clientsession(self.hass)
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=15), **kwargs) as resp:
            resp.raise_for_status()
            data = await resp.json(content_type=None)
        _CACHE[key] = (time.monotonic(), data)
        return data

    async def events(self) -> list[dict]:
        events = await self._calendar()
        await self._recover_results(events)
        return events

    async def _recover_results(self, events: list[dict]) -> None:
        """Match commencé depuis plus de 2 h 30 sans résultat : on le demande à Highlightly."""
        if not self.hl or self.league_id not in hl.NAMES:
            return
        now = datetime.now(timezone.utc)
        for e in events:
            if e["status"]["type"]["completed"]:
                continue
            kickoff = datetime.fromisoformat(e["date"].replace("Z", "+00:00"))
            if not timedelta(hours=2, minutes=30) < now - kickoff < timedelta(days=7):
                continue
            comp = e["competitions"][0]
            sides = comp["competitors"]
            try:
                m = await self.hl.result(self.league_id, kickoff, sides[0]["team"]["displayName"],
                                         sides[1]["team"]["displayName"])
            except Exception as err:  # noqa: BLE001
                _LOGGER.debug("Résultat Highlightly indisponible : %s", err)
                return
            if not m:
                continue
            goals, pens = hl.score_of(m)
            e["status"] = comp["status"] = {"type": {
                "state": "post", "completed": True, "description": m["state"]["description"]}}
            for i, c in enumerate(sides):
                c["score"] = str(goals[i])
                if pens:
                    c["shootoutScore"] = pens[i]

    async def _calendar(self) -> list[dict]:
        of_code, fd_code, zone = COMPETITIONS.get(self.league_id, (None, None, None))
        today = dt_util.now().date()
        season = today.year if today.month >= 7 else today.year - 1
        if self.league_id in openligadb.LEAGUES:
            return await self._openligadb(season)
        if self.api_key and fd_code:
            try:
                return await self._football_data(fd_code, season)
            except aiohttp.ClientResponseError as err:
                if not of_code:
                    raise
                _LOGGER.warning("football-data.org : HTTP %s, repli sur openfootball", err.status)
        if not of_code:
            if self.hl:
                return await self._highlightly(season)
            raise aiohttp.ClientError(f"Aucune source sans clé Highlightly pour {self.league_id}")
        return await self._openfootball(of_code, ZoneInfo(zone), season)

    async def _football_data(self, code: str, season: int) -> list[dict]:
        data = await self._json(
            FOOTBALL_DATA.format(code=code), 600,
            params={"season": str(season)}, headers={"X-Auth-Token": self.api_key},
        )
        out = []
        for m in data.get("matches", []):
            home, away = m["homeTeam"], m["awayTeam"]
            if not home.get("name") or not away.get("name"):
                continue  # adversaires pas encore connus
            score = m.get("score") or {}
            full, pen = score.get("fullTime") or {}, score.get("penalties") or {}
            finished = m.get("status") == "FINISHED" and full.get("home") is not None
            goals = [full.get("home"), full.get("away")]
            pens = None
            if finished and score.get("duration") == "PENALTY_SHOOTOUT" and pen.get("home") is not None:
                pens = [pen["home"], pen["away"]]
                goals = [goals[0] - pens[0], goals[1] - pens[1]]
            out.append(_event(
                datetime.fromisoformat(m["utcDate"].replace("Z", "+00:00")),
                home.get("shortName") or home["name"] if code != "FL1" else home["name"],
                away.get("shortName") or away["name"] if code != "FL1" else away["name"],
                goals, pens, m.get("matchday"),
                _STAGES.get(m.get("stage"), ""), season, finished,
            ))
        return out

    async def _openfootball(self, code: str, zone: ZoneInfo, season: int) -> list[dict]:
        url = OPENFOOTBALL.format(season=f"{season}-{(season + 1) % 100:02d}", code=code)
        data = await self._json(url, 6 * 3600)
        out = []
        for m in data.get("matches", []):
            score = m.get("score")
            goals = score.get("ft") if isinstance(score, dict) else score
            goals = goals if isinstance(goals, list) and len(goals) == 2 else None
            pens = score.get("p") if isinstance(score, dict) else None
            if isinstance(score, dict) and score.get("et"):
                goals = score["et"]
            number = re.search(r"\d+", m.get("round", ""))
            when = datetime.fromisoformat(f"{m['date']}T{m.get('time', '12:00')[:5]}").replace(tzinfo=zone)
            out.append(_event(
                when, m["team1"], m["team2"], goals, pens,
                int(number.group()) if number else None, "regular season", season, goals is not None,
            ))
        return out

    async def _openligadb(self, season: int) -> list[dict]:
        out = []
        for m in await openligadb.season_matches(self.hass, self.league_id, season):
            stamp = m.get("matchDateTimeUTC")
            if not stamp:
                continue
            goals = openligadb.final_score(m)
            out.append(_event(
                datetime.fromisoformat(stamp.replace("Z", "+00:00")),
                m["team1"]["teamName"], m["team2"]["teamName"], goals, None,
                (m.get("group") or {}).get("groupOrderID"), "regular season",
                season, goals is not None,
            ))
        return out

    async def _highlightly(self, season: int) -> list[dict]:
        if self.league_id not in uefa.COMPETITIONS:
            return self._from_rows(await self.hl.season(self.league_id, season), season, [])
        # Coupes d'Europe : dates et scores lus sur Wikipédia ; la liste Highlightly
        # (noms, journées, identifiants) n'est alors rechargée qu'une fois par semaine
        boxes = await uefa.boxes(self.hass, self.league_id, season)
        if boxes:
            events = self._from_rows(
                await self.hl.season(self.league_id, season, 7 * 86400), season, boxes)
            if not uefa.stale(events, boxes):
                return events
        return self._from_rows(await self.hl.season(self.league_id, season), season, boxes)

    def _from_rows(self, rows: list[dict], season: int, boxes: list) -> list[dict]:
        out = []
        now = datetime.now(timezone.utc)
        for m in rows:
            desc = m["state"]["description"]
            if desc in ("Cancelled", "Postponed"):
                continue
            goals, pens = hl.score_of(m)
            rnd = m.get("round") or ""
            number = re.search(r"\d+", rnd)
            low = rnd.lower()
            stage = ("regular season" if "regular" in low or low.isdigit()
                     else "league stage" if "league stage" in low else low)
            when = datetime.fromisoformat(m["date"].strip('"').replace("Z", "+00:00"))
            home, away = m["homeTeam"]["name"], m["awayTeam"]["name"]
            done = desc in hl.DONE and bool(goals)
            if boxes and not done:
                kickoff, score = uefa.match(boxes, home, away)
                if kickoff and abs(kickoff - when) <= timedelta(days=10):
                    when = kickoff
                if score and when < now - timedelta(hours=3):  # prolongation comprise
                    goals, done = score, True
            event = _event(
                when, home, away, goals, pens,
                int(number.group()) if number else None, stage, season, done,
            )
            event["hl_id"] = m.get("id")  # évite une recherche pour obtenir la fiche du match
            out.append(event)
        return out

    async def _overlay_live(self, events: list[dict], team_id: str | None = None) -> None:
        """Direct de l'équipe suivie ; les autres matchs sont seulement « En direct ».

        - autres matchs : « En direct » selon l'heure, sans score ni requête ; à partir de
          1 h 50, une requête toutes les 10 min par date jusqu'au score final ;

        Le calendrier de base oublie l'état du direct à chaque actualisation : il est donc
        mémorisé dans le cache Highlightly (conservé après un redémarrage).
        - match terminé : score final gardé, plus aucune requête ;
        - tous les matchs commencés à la mi-temps : 10 min entre deux requêtes ;
        - au-delà de 2 h 45, on continue seulement si le match était en cours (4 h au plus) ;
        - quota bas : requêtes espacées ; quota atteint : dernier score signalé comme figé.
        """
        now = datetime.now(timezone.utc)

        def _phase(m: dict | None) -> str:
            desc = ((m or {}).get("state") or {}).get("description")
            return "post" if desc in hl.DONE else "in" if desc in hl.LIVE else "pre"

        def _live_by_time(e: dict) -> None:
            comp = e["competitions"][0]
            e["status"] = comp["status"] = {
                "type": {"state": "in", "completed": False, "description": "", "name": ""},
                "displayClock": "",
            }
            for c in comp["competitors"]:
                c.pop("score", None)
                c.pop("shootoutScore", None)

        def _apply(e: dict, m: dict) -> None:
            phase = _phase(m)
            if phase == "pre":
                return
            desc = m["state"]["description"]
            goals, pens = hl.score_of(m)
            comp = e["competitions"][0]
            e["status"] = comp["status"] = {
                "type": {"state": phase, "completed": phase == "post",
                         "description": desc, "name": desc},
                "displayClock": hl.clock_of(m),
            }
            for i, c in enumerate(comp["competitors"]):
                if goals:
                    c["score"] = str(goals[i])
                if pens:
                    c["shootoutScore"] = pens[i]

        candidates = []
        for e in events:
            if e["status"]["type"].get("completed"):
                continue
            kickoff = datetime.fromisoformat(e["date"].replace("Z", "+00:00"))
            age = (now - kickoff).total_seconds()
            if not -300 < age < 7 * 86400:
                continue
            day = str(kickoff.astimezone(timezone.utc).date())
            sides = e["competitions"][0]["competitors"]
            home, away = (c["team"]["displayName"] for c in sides)
            key = f"{self.league_id}|{day}|{hl.plain(home)}|{hl.plain(away)}"
            final = await self.hl.recall(f"_final|{key}")
            if final:
                _apply(e, final)
                continue
            saved = await self.hl.recall(f"_state|{key}") or {}
            phase = _phase(saved.get("match"))
            followed = bool(team_id) and any(str(c["team"]["id"]) == team_id for c in sides)
            if age >= 4 * 3600 or (followed and age >= 2.75 * 3600 and phase != "in"):
                continue  # le rattrapage des résultats prend le relais
            desc = ((saved.get("match") or {}).get("state") or {}).get("description")
            if desc in ("Postponed", "Cancelled", "Abandoned"):
                continue
            if followed:
                if saved:
                    _apply(e, saved["match"])
            elif age >= 0:
                _live_by_time(e)
            candidates.append({"event": e, "day": day, "home": home, "away": away,
                               "key": key, "age": age, "saved": saved, "followed": followed})
        if not candidates:
            return

        # Scores déjà reçus (match touché dans une carte) : affichés pour tous, sans requête
        for c in candidates:
            if c["followed"] or c["age"] < 0:
                continue
            try:
                fetched, rows = await self.hl.peek(self.league_id, c["day"])
            except Exception as err:  # noqa: BLE001
                _LOGGER.debug("Highlightly cache %s : %s", c["day"], err)
                continue
            for m in rows:
                if not (hl.same_team(m.get("homeTeam", {}).get("name", ""), c["home"])
                        and hl.same_team(m.get("awayTeam", {}).get("name", ""), c["away"])):
                    continue
                phase = _phase(m)
                if phase != "pre" and hl.score_of(m)[0]:
                    _apply(c["event"], m)
                    if phase == "post":
                        self.hl.remember(f"_final|{c['key']}", m)
                    else:
                        # minute figée : on montre plutôt l'heure du relevé
                        c["event"]["status"]["displayClock"] = ""
                        c["event"]["live_data_at"] = datetime.fromtimestamp(fetched, timezone.utc).isoformat()
                        c["saved"] = {"match": m, "at": fetched}
                break

        mine = [c for c in candidates if c["followed"]]
        # Avec football-data, aucune requête de fin de match pour les équipes non suivies :
        # le score final en vient, Highlightly ne sert qu'en secours après 2 h 30.
        football_data = bool(self.api_key and COMPETITIONS.get(self.league_id, (None, None, None))[1])
        ending = [] if football_data else [
            c for c in candidates if not c["followed"] and c["age"] >= 110 * 60]
        started = [c for c in mine if c["age"] >= 0]
        half_time = bool(started) and all(
            ((c["saved"].get("match") or {}).get("state") or {}).get("description") == "Half time"
            for c in started)
        ttl = hl.HALF_TIME_TTL if half_time or not mine else hl.LIVE_TTL
        remaining = self.hl.remaining
        # pas plus de 10 min : au-delà, le client traite la donnée comme « hors direct »
        if remaining is not None and remaining <= 20:
            ttl = hl.HALF_TIME_TTL

        for day in sorted({c["day"] for c in mine + ending}):
            try:
                rows = await self.hl.day(self.league_id, day, ttl)
                fetched = await self.hl.day_fetched(self.league_id, day)
            except Exception as err:  # noqa: BLE001
                _LOGGER.debug("Highlightly day %s : %s", day, err)
                continue
            for c in (c for c in candidates if c["day"] == day):
                for m in rows:
                    if not (hl.same_team(m.get("homeTeam", {}).get("name", ""), c["home"])
                            and hl.same_team(m.get("awayTeam", {}).get("name", ""), c["away"])):
                        continue
                    phase = _phase(m)
                    if phase == "post" and hl.score_of(m)[0]:
                        self.hl.remember(f"_final|{c['key']}", m)
                        c["saved"] = {}
                    elif phase != "pre" or (m.get("state") or {}).get("description") in (
                            "Postponed", "Cancelled", "Abandoned"):
                        c["saved"] = {"match": m, "at": fetched}
                        self.hl.remember(f"_state|{c['key']}", c["saved"])
                    if c["followed"] or phase == "post":
                        _apply(c["event"], m)
                    elif (m.get("state") or {}).get("description") in (
                            "Postponed", "Cancelled", "Abandoned"):
                        c["event"]["status"] = c["event"]["competitions"][0]["status"] = {
                            "type": {"state": "pre", "completed": False}}
                    break

        if not self.hl.paused:
            return
        for c in candidates:
            e = c["event"]
            if c["age"] < 0 or e["status"]["type"].get("completed"):
                continue
            at = c["saved"].get("at")
            e["live_paused"] = True
            e["live_data_at"] = datetime.fromtimestamp(at, timezone.utc).isoformat() if at else None

    async def leaders(self, season: int) -> dict:
        """Buteurs et passeurs : football-data.org uniquement."""
        if self.league_id in openligadb.LEAGUES:
            data = await openligadb.season_matches(self.hass, self.league_id, season)
            rows = [{**p, "team": club(p["team"])["displayName"], "team_logo": PLACEHOLDER_LOGO,
                     "played": None, "photo": "", "birth": None} for p in openligadb.scorers(data)]
            return await self._with_logos({**_top(rows), "source": "OpenLigaDB", "note": ""})
        code = COMPETITIONS.get(self.league_id, (None, None, None))[1]
        if not (self.api_key and code):
            return await self._computed_leaders(season)
        data = await self._json(
            f"https://api.football-data.org/v4/competitions/{code}/scorers", 3600,
            params={"season": str(season), "limit": "50"}, headers={"X-Auth-Token": self.api_key})
        rows = []
        for r in data.get("scorers", []):
            team = r.get("team") or {}
            rows.append({
                "name": r["player"]["name"], "team": club(team.get("name") or "?")["displayName"],
                "team_logo": PLACEHOLDER_LOGO, "goals": r.get("goals") or 0,
                "assists": r.get("assists") or 0, "played": r.get("playedMatches"),
                "photo": "", "birth": r["player"].get("dateOfBirth"),
            })
        return await self._with_logos({**_top(rows), "source": "football-data.org", "note": ""})

    @property
    def has_leaders(self) -> bool:
        return bool(self.api_key or self.hl or self.league_id in openligadb.LEAGUES)

    @property
    def attribution(self) -> str:
        if self.league_id in openligadb.LEAGUES:
            return "Données OpenLigaDB (ODbL) – openligadb.de"
        _, code, _ = COMPETITIONS.get(self.league_id, (None, None, None))
        if code and self.api_key:
            return "Football data provided by the Football-Data.org API"
        if self.league_id in COMPETITIONS and COMPETITIONS[self.league_id][0]:
            return "Données openfootball (CC0)"
        return "Données Highlightly"

    async def _computed_leaders(self, season: int) -> dict:
        empty = {"scorers": [], "assisters": [], "source": "", "note": ""}
        if not self.hl or self.league_id not in hl.NAMES:
            return empty
        key_id = self.hl.key_id
        collectors = self.hass.data.setdefault("royal_foot_tv_stats", {})
        collector = collectors.setdefault(key_id, Collector(self.hass, self.hl, key_id))
        try:
            await collector.update(self.league_id, season)
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("Buteurs %s : %s", self.league_id, err)
        players, note = collector.totals(self.league_id)
        rows = [{**p, "team": club(p["team"])["displayName"], "team_logo": PLACEHOLDER_LOGO,
                 "played": None, "photo": "", "birth": None} for p in players]
        return await self._with_logos({**_top(rows), "source": "Highlightly", "note": note})

    async def _add_identities(self, rows: list[dict]) -> None:
        """Nom complet et date de naissance lus dans les effectifs football-data.org."""
        missing = [r for r in rows if not r.get("birth")]
        for code in ("FL1", "PL", "PD", "PPL", "DED", "BL1", "SA", "CL", "ELC"):
            if not missing:
                return
            try:
                data = await self._json(
                    f"https://api.football-data.org/v4/competitions/{code}/teams", 86400,
                    headers={"X-Auth-Token": self.api_key})
            except aiohttp.ClientResponseError as err:
                _LOGGER.debug("Effectifs %s indisponibles : %s", code, err.status)
                if err.status == 429:  # quota atteint : la suite au prochain passage
                    return
                continue
            except Exception as err:  # noqa: BLE001
                _LOGGER.debug("Effectifs %s indisponibles : %s", code, err)
                continue
            squads: dict[str, list] = {}
            for team in data.get("teams") or []:
                for alias in (team.get("name"), team.get("shortName")):
                    if alias:
                        squads[club(alias)["id"]] = team.get("squad") or []
            for row in list(missing):
                player = identify(row["name"], squads.get(club(row["team"])["id"], []))
                if player and player.get("dateOfBirth"):
                    row["birth"] = player["dateOfBirth"]
                    row["full_name"] = player["name"]
                    missing.remove(row)
                    _LOGGER.debug("Identité %s : %s, né le %s", row["name"], player["name"], row["birth"])

    async def _with_logos(self, found: dict) -> dict:
        rows = found["scorers"] + found["assisters"]
        if self.api_key:
            await self._add_identities(rows)
        teams = [{"displayName": r["team"]} for r in rows]
        await logos.apply(self.hass, teams)
        for row, team in zip(rows, teams):
            row["team_logo"] = team["logo"]
        return found

    async def _add_venues(self, events: list[dict], team_id: str | None) -> None:
        """Lieu des matchs : stade habituel de l'équipe qui reçoit."""
        if self.league_id == "coupe_de_france":
            return  # terrains souvent déplacés : le lieu est géré par schedule.py
        stadiums: dict[str, str] = {}
        _, code, _ = COMPETITIONS.get(self.league_id, (None, None, None))
        if self.api_key and code:
            try:
                data = await self._json(
                    f"https://api.football-data.org/v4/competitions/{code}/teams", 86400,
                    headers={"X-Auth-Token": self.api_key})
                for t in data.get("teams", []):
                    if t.get("venue"):
                        stadiums[club(t.get("name") or "?")["id"]] = t["venue"]
                        stadiums[club(t.get("shortName") or "?")["id"]] = t["venue"]
            except Exception as err:  # noqa: BLE001
                _LOGGER.debug("Stades football-data indisponibles : %s", err)
        now = datetime.now(timezone.utc)
        upcoming = sorted(
            (e for e in events if not e["status"]["type"]["completed"]
             and datetime.fromisoformat(e["date"].replace("Z", "+00:00")) > now - timedelta(hours=3)),
            key=lambda e: e["date"])
        ids = lambda e: [c["team"]["id"] for c in e["competitions"][0]["competitors"]]
        # Highlightly (1 requête par match, gardée 1 jour) : seulement les matchs affichés
        abroad = lambda e: known_stadiums.relocated(e["competitions"][0]["competitors"][0]["team"]["displayName"])
        wanted = ([e for e in upcoming if str(team_id) in ids(e)][:1] + upcoming[:1]
                  + [e for e in upcoming if abroad(e)][:3])
        pages: dict[int, list] = {}
        lookups = [6]  # recherches Wikidata par passage ; le reste vient aux suivants
        for e in events:
            comp = e["competitions"][0]
            home = comp["competitors"][0]["team"]
            club_name = home["displayName"]
            europe = self.league_id in uefa.COMPETITIONS
            away_ground = abroad(e) or (europe and known_stadiums.elsewhere_in_europe(club_name))
            # 1. table intégrée (noms à jour, avec la ville), 2. football-data
            name, source = (None, "") if away_ground else (known_stadiums.venue(club_name), "registre")
            if europe:  # le lieu du match prime sur le stade habituel
                season = e["season"]["year"]
                if season not in pages:
                    pages[season] = await uefa.boxes(self.hass, self.league_id, season)
                place = uefa.venue_for(pages[season], club_name,
                                       comp["competitors"][1]["team"]["displayName"])
                if place:
                    name, source = uefa.pretty(place, known_stadiums.venue(club_name)), "wikipedia"
            if not name and not away_ground:
                name, source = stadiums.get(home["id"]), "football-data"
            if not name and self.hl and self.league_id in hl.NAMES and e in wanted:
                try:
                    kickoff = datetime.fromisoformat(e["date"].replace("Z", "+00:00"))
                    away = comp["competitors"][1]["team"]["displayName"]
                    record = f"lieu|{self.league_id}|{kickoff.date()}|{hl.plain(club_name)}|{hl.plain(away)}"
                    saved = await self.hl.archived(record)
                    if saved and (saved[1] or time.time() - saved[0] < 86400):
                        name, source = saved[1], "highlightly"
                    else:
                        found = await self.hl.find(self.league_id, kickoff, club_name, away, False)
                        if found:
                            detail = await self.hl.get(f"/matches/{found['id']}", 86400)
                            detail = detail[0] if isinstance(detail, list) else detail
                            name, source = (detail.get("venue") or {}).get("name"), "highlightly"
                        await self.hl.archive(record, name or "")
                except Exception as err:  # noqa: BLE001
                    _LOGGER.debug("Stade Highlightly indisponible : %s", err)
            if not name and not away_ground and e in upcoming:
                name, source = await wikidata.stadium(self.hass, club_name, lookups), "wikidata"
            if name:
                comp["venue"] = {"fullName": name, "usual": source == "wikidata", "source": source}

    async def fetch(self, team_id: str | None = None):
        events = await self.events()
        self.last_events = events
        await logos.apply(self.hass, [c["team"] for e in events for c in e["competitions"][0]["competitors"]])
        await self._add_venues(events, team_id)
        await schedule.apply(self.hass, self.league_id, events, self.hl)
        await corrections.apply(self.hass, self.league_id, events)
        # Live de toute la journée (1 req / ~5 min grâce au cache), même sans équipe favorite
        if self.hl and self.league_id in hl.NAMES:
            events = [{**e, "competitions": [{**e["competitions"][0], "competitors": [
                dict(c) for c in e["competitions"][0]["competitors"]]}]} for e in events]
            try:
                await self._overlay_live(events, str(team_id) if team_id else None)
            except Exception as err:  # noqa: BLE001
                _LOGGER.warning("Direct Highlightly indisponible : %s", err)
        self.live_paused = any(e.get("live_paused") for e in events)
        return standings(events), events

    async def teams(self) -> list[dict]:
        found = {}
        for e in await self.events():
            for c in e["competitions"][0]["competitors"]:
                found[c["team"]["id"]] = c["team"]
        return list(found.values())

    async def team_colors(self, team_id):
        return None, None


def make_source(hass, data) -> PublicSource:
    """Source d'après la configuration."""
    return PublicSource(hass, data["league"], data.get("api_key", ""), data.get("highlightly_key", ""))
