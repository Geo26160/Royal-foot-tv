"""Highlightly (clé personnelle, 100 requêtes/jour) : calendrier de secours, direct, détails."""
from __future__ import annotations

import asyncio
import hashlib
import logging
import re
import time
from datetime import datetime, timedelta, timezone

import aiohttp

from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store

from . import registry

_LOGGER = logging.getLogger(__name__)
BASE = "https://soccer.highlightly.net"
RESERVE = 5  # requêtes gardées en réserve sur le quota du jour
LIVE_TTL = 290  # direct : une requête toutes les 5 minutes
HALF_TIME_TTL = 600  # mi-temps : rien ne change
DAY = 86400
STARTUP_GRACE = 900  # après un redémarrage : 15 min sur le cache seul (hors direct)
KEEP_ARCHIVE = 330 * DAY  # fiches, compositions et lieux : toute la saison
KEEP_LONG = 30 * DAY  # calendriers et compétitions gardés en secours

# compétition : (pays, noms possibles de la ligue)
NAMES = {
    "ligue1": ("France", ["ligue 1"]),
    "ligue2": ("France", ["ligue 2"]),
    "coupe_de_france": ("France", ["coupe de france"]),
    "premier_league": ("England", ["premier league"]),
    "laliga": ("Spain", ["la liga", "laliga", "primera division"]),
    "bundesliga": ("Germany", ["bundesliga"]),
    "bundesliga2": ("Germany", ["2. bundesliga"]),
    "liga3": ("Germany", ["3. liga"]),
    "serie_a": ("Italy", ["serie a"]),
    "liga_portugal": ("Portugal", ["primeira liga", "liga portugal"]),
    "jupiler_pro": ("Belgium", ["jupiler pro league", "first division a"]),
    "uefa_cl": ("World", ["uefa champions league", "champions league"]),
    "uefa_el": ("World", ["uefa europa league", "europa league"]),
    "uefa_conf": ("World", ["uefa europa conference league", "uefa conference league", "conference league"]),
}
LIVE = {"First half": "", "Second half": "", "Half time": "MT", "Extra time": "Prol.",
        "Break time": "Pause", "Penalties": "TAB", "In progress": "", "Interrupted": "Interrompu"}
DONE = ("Finished", "Finished after penalties", "Finished after extra time", "Awarded")
# displayName Highlightly (normalisé) -> clé lue par la carte
STATS = {
    "possession": "possessionPct", "ball possession": "possessionPct",
    "total shots": "totalShots", "shots off target": "shotsOffTarget", "shots on target": "shotsOnTarget", "shots on goal": "shotsOnTarget",
    "blocked shots": "blockedShots", "corners": "wonCorners", "corner kicks": "wonCorners",
    "offsides": "offsides", "fouls": "foulsCommitted", "yellow cards": "yellowCards",
    "red cards": "redCards", "total passes": "totalPasses", "passes": "totalPasses",
    "successful passes": "accuratePasses", "accurate passes": "accuratePasses",
    "goalkeeper saves": "saves", "saves": "saves", "tackles": "totalTackles",
    "interceptions": "interceptions", "crosses": "totalCrosses", "successful crosses": "accurateCrosses",
    "long balls": "totalLongBalls", "successful long balls": "accurateLongBalls",
    "clearances": "totalClearance",
}


def plain(text: str) -> str:
    from .sources import _plain
    return _plain(text or "")


def player_key(name: str) -> str:
    """« Amine Gouiri » et « A. Gouiri » donnent la même clé."""
    words = plain((name or "").translate(str.maketrans("øØłŁđĐ", "oOlLdD"))).split()
    return f"{words[0][0]} {words[-1]}" if len(words) > 1 else " ".join(words)


def same_team(a: str, b: str) -> bool:
    """Correspondance des noms de clubs entre sources."""
    from .sources import club
    x, y = plain(club(a)["displayName"]), plain(club(b)["displayName"])
    if x == y:
        return True
    if registry.canonical(a) and registry.canonical(b):
        return False  # deux clubs connus et différents (« Marseille » / « Marseille Endoume »)
    if "paris fc" in (x, y):  # à ne pas confondre avec le Paris Saint-Germain
        return False
    skip = {"fc", "ac", "as", "sc", "cf", "rc", "club", "de", "stade", "olympique"}
    xs, ys = set(x.split()) - skip, set(y.split()) - skip
    return bool(xs and ys) and (xs <= ys or ys <= xs)


def score_of(match: dict) -> tuple[list | None, list | None]:
    score = (match.get("state") or {}).get("score") or {}
    pair = lambda t: [int(v) for v in re.findall(r"\d+", t)] if t else None
    current, pens = pair(score.get("current")), pair(score.get("penalties"))
    return (current if current and len(current) == 2 else None,
            pens if pens and len(pens) == 2 else None)


def clock_of(match: dict) -> str:
    state = match.get("state") or {}
    label = LIVE.get(state.get("description"), "")
    if label:
        return label
    return f"{state['clock']}'" if state.get("clock") is not None else ""


class Client:
    """Un client par clé : cache persistant et suivi du quota."""

    def __init__(self, hass, key: str) -> None:
        self.hass = hass
        self.key = key
        self.remaining: int | None = None
        self._day = None
        digest = hashlib.sha256(key.encode()).hexdigest()[:10]
        self.key_id = digest
        self._store = Store(hass, 1, f"royal_foot_tv.highlightly_{digest}")
        self._cache: dict | None = None
        self._archive_store = Store(hass, 1, "royal_foot_tv.archive")
        self._archive: dict | None = None
        self._pace: dict[str, str] = {}
        self._locks: dict[str, asyncio.Lock] = {}
        self._started = time.monotonic()  # un client est créé une fois par démarrage

    @property
    def starting(self) -> bool:
        return time.monotonic() - self._started < STARTUP_GRACE

    async def _load(self) -> None:
        if self._cache is None:
            data = await self._store.async_load() or {}
            if self._cache is None:
                self._cache = data
                saved = data.get("_quota")
                if saved and saved[1]["day"] == str(datetime.now(timezone.utc).date()):
                    self._day, self.remaining = datetime.now(timezone.utc).date(), saved[1]["n"]

    async def archived(self, key: str):
        """(date d'enregistrement, donnée) ou None. Ne coûte aucune requête."""
        if self._archive is None:
            data = await self._archive_store.async_load() or {}
            if self._archive is None:
                self._archive = data
        return self._archive.get(key)

    async def archive(self, key: str, value) -> None:
        await self.archived(key)
        now = time.time()
        self._archive = {k: v for k, v in self._archive.items() if now - v[0] < KEEP_ARCHIVE}
        self._archive[key] = [now, value]
        self._archive_store.async_delay_save(lambda: self._archive, 10)

    def usage(self) -> dict:
        """Requêtes envoyées aujourd'hui, par usage."""
        saved = (self._cache or {}).get("_usage")
        if saved and saved[1]["day"] == str(datetime.now(timezone.utc).date()):
            return dict(saved[1]["counts"])
        return {}

    def _count(self, path: str, params: dict | None, keep: bool) -> None:
        if path == "/matches":
            kind = "calendrier" if "season" in (params or {}) else "direct"
        elif path.startswith("/matches/"):
            kind = "fiches de match" if keep else "buteurs"
        elif path.startswith("/lineups/"):
            kind = "compositions"
        else:
            kind = "compétitions"
        counts = self.usage()
        counts[kind] = counts.get(kind, 0) + 1
        self._cache["_usage"] = [time.time(), {"day": str(datetime.now(timezone.utc).date()), "counts": counts}]
        self._store.async_delay_save(lambda: self._cache, 5)

    async def get(self, path: str, ttl: int, params: dict | None = None, keep: bool = True):
        await self._load()
        key = f"{path}?{sorted((params or {}).items())}"
        # une seule requête à la fois pour la même donnée (plusieurs compétitions au démarrage)
        async with self._locks.setdefault(key, asyncio.Lock()):
            return await self._get(key, path, ttl, params, keep)

    async def _get(self, key: str, path: str, ttl: int, params: dict | None, keep: bool):
        hit = self._cache.get(key)
        if hit:
            fresh = time.time() - hit[0] < ttl
            # juste après un redémarrage, le cache suffit, même expiré (sauf le direct)
            if fresh or (self.starting and ttl > HALF_TIME_TTL):
                return hit[1]
        today = datetime.now(timezone.utc).date()
        if today != self._day:
            self._day, self.remaining = today, None
        if self.remaining is not None and self.remaining <= RESERVE:
            if hit:
                return hit[1]
            raise aiohttp.ClientError("Quota Highlightly du jour presque épuisé")
        session = async_get_clientsession(self.hass)
        self._count(path, params, keep)
        try:
            async with session.get(
                f"{BASE}{path}", params=params, headers={"x-rapidapi-key": self.key},
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resp:
                left = resp.headers.get("x-ratelimit-requests-remaining")
                if left and left.isdigit():
                    self.remaining = int(left)
                    self._cache["_quota"] = [time.time(), {"day": str(today), "n": self.remaining}]
                    self._store.async_delay_save(lambda: self._cache, 5)
                resp.raise_for_status()
                data = await resp.json(content_type=None)
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as err:
            if hit and ttl > HALF_TIME_TTL:  # panne ou quota : mieux vaut l'ancienne donnée
                _LOGGER.warning("Highlightly indisponible, cache conservé : %s", err)
                return hit[1]
            raise
        if not keep:
            return data
        # 4 jours d'historique ; 30 pour les calendriers et la liste des compétitions
        self._cache = {k: v for k, v in self._cache.items()
                       if time.time() - v[0] < (KEEP_LONG if "'season'" in k or k.startswith(("/leagues", "_final"))
                                                else 4 * DAY)}
        self._cache[key] = [time.time(), data]
        self._store.async_delay_save(lambda: self._cache, 5)
        return data

    async def match_detail(self, found: dict, popup: bool) -> dict:
        """Fiche d'un match. En direct, pop-up fermé, elle n'est redemandée que si le score change."""
        await self._load()
        path = f"/matches/{found['id']}"
        hit = self._cache.get(f"{path}?[]")
        old = (hit[1][0] if isinstance(hit[1], list) else hit[1]) if hit else None
        state = found.get("state") or {}
        desc = state.get("description")
        score = (state.get("score") or {}).get("current")
        seen_key = f"_seen|{found['id']}"
        seen = (self._cache.get(seen_key) or [0, {}])[1]
        retried = bool(seen.get("retried")) and seen.get("score") == score
        retry = False
        if desc in DONE:  # une dernière fois à la fin
            ttl = DAY if old and (old.get("state") or {}).get("description") in DONE else 0
        elif desc not in LIVE:
            ttl = 1800
        elif not old or popup:
            ttl = LIVE_TTL
        elif seen.get("score") != score:
            ttl = 0
        else:
            goals = sum(score_of(found)[0] or [])
            named = sum(1 for e in old.get("events") or []
                        if plain(e.get("type")) in ("goal", "own goal", "penalty"))
            # buteur pas encore publié : un seul nouvel essai, 5 minutes plus tard
            retry = named < goals and not retried and time.time() - hit[0] >= LIVE_TTL
            ttl = 0 if retry else DAY
        try:
            data = await self.get(path, ttl)
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError):
            if not old:
                raise
            data = old
        new = self._cache.get(f"{path}?[]")
        if new and (not hit or new[0] != hit[0]):
            self._cache[seen_key] = [time.time(), {"score": score, "retried": retried or retry}]
        match = data[0] if isinstance(data, list) else data
        # score et minute viennent de la liste du jour, plus récente que la fiche gardée
        return match if desc in DONE else {**match, "state": state}

    async def lineups(self, match_id, kickoff: datetime) -> dict | None:
        """Compositions gardées en cache ; demandées seulement à l'ouverture de l'onglet."""
        await self._load()
        path = f"/lineups/{match_id}"
        saved = await self.archived(f"compos|{match_id}")
        if saved:
            return saved[1]
        hit = self._cache.get(f"{path}?[]")
        until = kickoff - datetime.now(timezone.utc)
        # compositions complètes relevées après le coup d'envoi : elles ne changent plus
        if hit and hit[0] >= kickoff.timestamp() and full_lineups(hit[1]):
            await self.archive(f"compos|{match_id}", hit[1])
            return hit[1]
        # publiées environ 15 min avant : aucune demande plus de 30 min à l'avance
        if until > timedelta(minutes=30):
            return hit[1] if hit else None
        try:
            ttl = DAY
            if until > -timedelta(hours=3):  # pas encore publiées : nouvel essai après 5 min
                ttl = 600 if hit and full_lineups(hit[1]) else 290
            data = await self.get(path, ttl)
            if until <= timedelta(0) and full_lineups(data):
                await self.archive(f"compos|{match_id}", data)
            return data
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError):
            if hit:
                return hit[1]
            raise

    async def venue_unknown(self, match_id) -> bool:
        """Lieu déjà cherché sans succès depuis moins de 24 h."""
        await self._load()
        hit = self._cache.get(f"_novenue|{match_id}")
        return bool(hit) and time.time() - hit[0] < DAY

    async def league(self, league_id: str) -> dict:
        country, names = NAMES[league_id]
        data = await self.get("/leagues", 86400 * 2, {"countryName": country, "limit": "100"})
        for name in names:
            for item in data.get("data", []):
                if plain(item.get("name")) == plain(name):
                    return item
        raise aiohttp.ClientError(f"Compétition introuvable chez Highlightly : {names[0]}")

    async def recall(self, key: str):
        await self._load()
        hit = self._cache.get(key)
        return hit[1] if hit else None

    def remember(self, key: str, value) -> None:
        self._cache[key] = [time.time(), value]
        self._store.async_delay_save(lambda: self._cache, 5)

    @property
    def paused(self) -> bool:
        """Quota du jour atteint : plus aucune requête jusqu'à minuit UTC."""
        return (self._day == datetime.now(timezone.utc).date()
                and self.remaining is not None and self.remaining <= RESERVE)

    async def peek(self, league_id: str, date: str) -> tuple[float | None, list[dict]]:
        """Liste du jour déjà en cache (heure de réception, matchs), sans demander les matchs."""
        await self._load()
        league = await self.league(league_id)
        params = {"leagueId": str(league["id"]), "date": date}
        hit = self._cache.get(f"/matches?{sorted(params.items())}")
        return (hit[0], hit[1].get("data", [])) if hit else (None, [])

    async def day_fetched(self, league_id: str, date: str) -> float | None:
        """Heure à laquelle la liste du jour en cache a été reçue."""
        league = await self.league(league_id)
        params = {"leagueId": str(league["id"]), "date": date}
        hit = self._cache.get(f"/matches?{sorted(params.items())}")
        return hit[0] if hit else None

    async def day(self, league_id: str, date: str, ttl: int) -> list[dict]:
        league = await self.league(league_id)
        data = await self.get("/matches", ttl, {"leagueId": str(league["id"]), "date": date})
        return data.get("data", [])

    def _season_ttl(self, league: str, season: int) -> int:
        """1 jour si un match approche ou s'est joué depuis le dernier chargement, sinon 3 jours."""
        rows, fetched, offset = [], None, 0
        while offset < 1000:
            params = {"leagueId": league, "season": str(season), "limit": "100", "offset": str(offset)}
            hit = (self._cache or {}).get(f"/matches?{sorted(params.items())}")
            if not hit:
                break
            rows += hit[1].get("data", [])
            fetched = hit[0] if fetched is None else min(fetched, hit[0])
            offset += 100
        if fetched is None:
            return DAY
        now = time.time()
        for m in rows:
            try:
                kickoff = datetime.fromisoformat(m["date"].strip('"').replace("Z", "+00:00")).timestamp()
            except (KeyError, ValueError):
                continue
            if fetched - 3 * 3600 < kickoff < now - 2 * 3600 or now - 6 * 3600 < kickoff < now + 2 * DAY:
                return DAY
        return 3 * DAY

    async def season(self, league_id: str, season: int, max_age: int | None = None) -> list[dict]:
        league = await self.league(league_id)
        ttl = max_age or self._season_ttl(str(league["id"]), season)
        out, offset = [], 0
        while offset < 1000:
            data = await self.get("/matches", ttl, {
                "leagueId": str(league["id"]), "season": str(season),
                "limit": "100", "offset": str(offset)})
            rows = data.get("data", [])
            out += rows
            offset += 100
            if len(rows) < 100 or offset >= (data.get("pagination") or {}).get("totalCount", 0):
                break
        return out

    async def result(self, league_id: str, kickoff: datetime, home: str, away: str):
        """Résultat d'un match passé. Une requête par journée, puis gardé sur disque."""
        await self._load()
        key = f"_final|{league_id}|{kickoff.astimezone(timezone.utc).date()}|{plain(home)}|{plain(away)}"
        if key in self._cache:
            return self._cache[key][1]
        age = datetime.now(timezone.utc) - kickoff
        ttl = 1800 if age < timedelta(hours=12) else 6 * 3600
        match = await self.find(league_id, kickoff, home, away, False, ttl)
        if match and (match.get("state") or {}).get("description") in DONE and score_of(match)[0]:
            self._cache[key] = [time.time(), match]
            self._store.async_delay_save(lambda: self._cache, 5)
            return match
        return None

    async def live(self, league_id: str, kickoff: datetime, home: str, away: str):
        """Direct économe : 5 min, pause à la mi-temps, plus rien après le coup de sifflet final."""
        await self._load()
        key = f"_final|{league_id}|{kickoff.astimezone(timezone.utc).date()}|{plain(home)}|{plain(away)}"
        if key in self._cache:
            return self._cache[key][1]
        ttl = HALF_TIME_TTL if self._pace.get(key) == "Half time" else LIVE_TTL
        match = await self.find(league_id, kickoff, home, away, True, ttl)
        if match:
            desc = (match.get("state") or {}).get("description")
            self._pace[key] = desc
            if desc in DONE and score_of(match)[0]:
                self._cache[key] = [time.time(), match]
                self._store.async_delay_save(lambda: self._cache, 5)
        return match

    async def find(self, league_id: str, kickoff: datetime, home: str, away: str, live: bool,
                   ttl: int | None = None):
        date = kickoff.astimezone(timezone.utc).date()
        for delta in (0, -1, 1):
            rows = await self.day(league_id, str(date + timedelta(days=delta)), ttl or (LIVE_TTL if live else 3600))
            for m in rows:
                if same_team(m["homeTeam"]["name"], home) and same_team(m["awayTeam"]["name"], away):
                    return m
            if rows:
                break
        return None


def client(hass, key: str) -> Client:
    clients = hass.data.setdefault("royal_foot_tv_highlightly", {})
    if key not in clients:
        clients[key] = Client(hass, key)
    return clients[key]


def full_lineups(data) -> bool:
    """Les deux onze de départ sont connus."""
    return all(sum(len(row) for row in ((data or {}).get(side) or {}).get("initialLineup") or []) >= 11
               for side in ("homeTeam", "awayTeam"))


def summary(match: dict, lineups: dict | None) -> dict:
    """Convertit un match Highlightly au format lu par les cartes."""
    state = match.get("state") or {}
    desc = state.get("description")
    phase = "post" if desc in DONE else "in" if desc in LIVE else "pre"
    goals, pens = score_of(match)
    teams = {"home": match["homeTeam"], "away": match["awayTeam"]}
    comps = []
    for i, (side, team) in enumerate(teams.items()):
        comps.append({"homeAway": side, "team": {"id": str(team["id"])},
                      "score": str(goals[i]) if goals and phase != "pre" else None})
    status = {"type": {"state": phase, "name": "halftime" if desc == "Half time" else desc},
              "displayClock": clock_of(match)}

    events = []
    for n, e in enumerate(match.get("events") or []):
        kind = plain(e.get("type"))
        code = {"goal": "goal", "own goal": "own-goal", "penalty": "penalty---scored",
                "yellow card": "yellow-card", "red card": "red-card"}.get(kind)
        if not code:
            continue
        name = e.get("player") or "?"
        events.append({
            "id": n, "type": {"type": code}, "scoringPlay": "card" not in code,
            "team": {"id": str((e.get("team") or {}).get("id"))},
            "participants": [{"athlete": {"id": player_key(name), "shortName": name, "displayName": name}}],
            "clock": {"displayValue": str(e.get("time") or "")},
        })
    subs_in, subs_out = set(), set()
    for e in match.get("events") or []:
        if plain(e.get("type")) == "substitution":
            subs_out.add(player_key(e.get("player")))
            subs_in.add(player_key(e.get("substituted")))

    box = []
    for block in match.get("statistics") or []:
        side = "home" if block["team"]["id"] == teams["home"]["id"] else "away"
        rows = []
        for s in block.get("statistics") or []:
            key = STATS.get(plain(s.get("displayName")))
            if not key:
                continue
            value = s.get("value")
            if key == "possessionPct" and isinstance(value, (int, float)) and value <= 1:
                value = round(value * 100)
            rows.append({"name": key, "displayValue": value})
        found = {r["name"]: r["displayValue"] for r in rows}
        if "totalShots" not in found and "shotsOffTarget" in found:
            total = sum(found.get(k) or 0 for k in ("shotsOnTarget", "shotsOffTarget", "blockedShots"))
            rows.append({"name": "totalShots", "displayValue": total})
        box.append({"homeAway": side, "team": {}, "statistics": rows,
                    "noms": [s.get("displayName") for s in block.get("statistics") or []]})

    rosters = []
    for side, key in (("home", "homeTeam"), ("away", "awayTeam")):
        team = (lineups or {}).get(key)
        if not team:
            continue
        players = [(p, True) for row in team.get("initialLineup") or [] for p in row]
        players += [(p, False) for p in team.get("substitutes") or []]
        roster = []
        for p, starter in players:
            name = p.get("name") or "?"
            pos = {"position": {"abbreviation": (p.get("position") or " ")[0]}}
            roster.append({
                "starter": starter, "jersey": str(p.get("number") or ""), **pos,
                "athlete": {"id": player_key(name), "displayName": name,
                            "lastName": name.split()[-1], **pos},
                "subbedIn": player_key(name) in subs_in, "subbedOut": player_key(name) in subs_out,
            })
        rosters.append({"homeAway": side, "formation": team.get("formation"), "roster": roster})

    proba = None
    predictions = match.get("predictions") or {}
    rows = predictions.get("prematch") or []
    if rows:
        latest = max(rows, key=lambda r: r.get("generatedAt", ""))["probabilities"]
        num = lambda k: round(float(str(latest.get(k) or "0").rstrip("%")))
        proba = {"home": num("home"), "draw": num("draw"), "away": num("away")}

    return {"header": {"competitions": [{"competitors": comps, "status": status}]},
            "keyEvents": events, "boxscore": {"teams": box}, "rosters": rosters,
            "probabilities": proba,
            "live": {"state": phase, "clock": clock_of(match), "goals": goals, "pens": pens}}
