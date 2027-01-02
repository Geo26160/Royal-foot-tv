"""Coordinateur de données pour l'intégration Royal Foot TV (sources publiques + chaînes footao)."""
from __future__ import annotations

import asyncio
import logging
import re
import unicodedata
from collections import Counter
from datetime import datetime, timedelta
from typing import Any

import aiohttp

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .teams import display_name, level_for
from .const import (
    CONF_LEAGUE,
    CONF_TEAM_ID,
    CONF_TEAM_NAME,
    DOMAIN,
    LEAGUES,
    LEAGUE_COUPE_DE_FRANCE,
    SCAN_INTERVAL_DEFAULT,
    SCAN_INTERVAL_LIVE,
    SCAN_INTERVAL_MATCHDAY,
    SYNC_STATUS_FETCHING,
    SYNC_STATUS_PROVIDER_UNAVAILABLE,
    SYNC_STATUS_RATE_LIMITED,
    SYNC_STATUS_READY,
)
from .footao import FootaoClient
from .schedule import is_placeholder
from . import photos as _photos
from .sources import PLACEHOLDER_LOGO

_LOGGER = logging.getLogger(__name__)

# Fenêtre autour d'aujourd'hui
_DAYS_BEHIND = 70
_DAYS_AHEAD = 45
_DAYS_SEASON = 330
# Le calendrier de l'équipe couvre une année entière : on ne le recharge pas à chaque tour
_SCHEDULE_TTL = timedelta(minutes=30)
# Buteurs / passeurs : rechargés au plus toutes les heures (10 min tant qu'aucune donnée)
_LEADERS_TTL = timedelta(hours=1)
_LEADERS_RETRY = timedelta(minutes=10)


def _score_value(raw: Any) -> int | None:
    """Score entier ; reçu en texte, en nombre ou en dictionnaire."""
    if isinstance(raw, dict):
        raw = raw.get("displayValue", raw.get("value"))
    try:
        return int(float(raw))
    except (TypeError, ValueError):
        return None


def _clock_of(event: dict) -> str | None:
    """Temps de jeu d'un match en cours (« 29' », « 45'+2' ») ; « HALFTIME » à la mi-temps."""
    comp = (event.get("competitions") or [{}])[0]
    status = event.get("status") or comp.get("status") or {}
    stype = status.get("type") or {}
    if stype.get("state") != "in":
        return None
    if "halftime" in str(stype.get("name", "")).lower():
        return "HALFTIME"
    clock = str(status.get("displayClock") or stype.get("shortDetail") or "").strip()
    return clock or None


def _shootout_of(event: dict, comp: dict, home: dict, away: dict) -> dict | None:
    """Tirs au but (champ shootoutScore) ; None si le match n'est pas allé aux t.a.b."""
    hs, a_s = _score_value(home.get("shootoutScore")), _score_value(away.get("shootoutScore"))
    status = (event.get("status") or comp.get("status") or {}).get("type") or {}
    text = " ".join(str(status.get(k, "")) for k in ("name", "description", "detail", "shortDetail")).lower()
    if hs is None or a_s is None:
        return None
    if hs == 0 and a_s == 0 and "pen" not in text and "shootout" not in text:
        return None
    return {"home": hs, "away": a_s}


_WORD_ORDINALS = {
    "first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5,
    "sixth": 6, "seventh": 7, "eighth": 8, "ninth": 9, "tenth": 10,
}


def _stage_text(event: dict) -> str:
    """Rassemble en minuscules tout ce que la source dit de la phase du match."""
    comp = (event.get("competitions") or [{}])[0]
    ctype = comp.get("type") or {}
    parts = [
        (event.get("season") or {}).get("slug"),
        ctype.get("text"), ctype.get("abbreviation"), ctype.get("slug"),
        (event.get("week") or {}).get("text"),
    ]
    for note in (comp.get("notes") or []) + (event.get("notes") or []):
        parts.append(note.get("headline") or note.get("text"))
    return " | ".join(str(p).lower().replace("-", " ") for p in parts if p)


def parse_stage(text: str) -> tuple[str | None, int | None]:
    """Phase d'après le texte de la source : (clé, numéro).

    Clés : league (championnat / phase de classement), r64, r32, r16, qf, sf,
    final, third, playoff, round (tour numéroté, avec son numéro).
    """
    t = text or ""
    for key, pats in (
        ("r64", ("round of 64", "1/32")),
        ("r32", ("round of 32", "1/16")),
        ("r16", ("round of 16", "1/8")),
        ("qf", ("quarter",)),
        ("sf", ("semi",)),
        ("third", ("third place", "3rd place")),
        ("playoff", ("play off", "playoff")),
    ):
        if any(p in t for p in pats):
            return key, None
    if re.search(r"\bfinal\b", t):
        return "final", None
    m = re.search(r"(\d+)\s*(?:st|nd|rd|th)?\s+round|round\s+(\d+)", t)
    if m:
        return "round", int(m.group(1) or m.group(2))
    m = re.search(r"\b(" + "|".join(_WORD_ORDINALS) + r")\s+round", t)
    if m:
        return "round", _WORD_ORDINALS[m.group(1)]
    if any(p in t for p in ("league phase", "league stage", "regular season", "group", "matchday")):
        return "league", None
    return None, None


def _season_of(event_year: Any, kickoff: datetime) -> int:
    """Année de début de saison (juillet → juin)."""
    if isinstance(event_year, int):
        return event_year
    return kickoff.year if kickoff.month >= 7 else kickoff.year - 1


def team_logo(team: dict) -> str:
    """URL du logo : champ « logo », sinon logos[0], sinon image neutre."""
    if team.get("logo"):
        return team["logo"]
    logos = team.get("logos") or []
    if logos and logos[0].get("href"):
        return logos[0]["href"]
    return PLACEHOLDER_LOGO


def normalize_event(event: dict) -> dict | None:
    """Transforme un événement de la source en dict simple (format utilisé par les cartes)."""
    try:
        comp = event["competitions"][0]
        sides = {c["homeAway"]: c for c in comp["competitors"]}
        home, away = sides["home"], sides["away"]
        return {
            "id": str(event["id"]),
            "kickoff": datetime.fromisoformat(event["date"].replace("Z", "+00:00")),
            "state": RoyalFootCoordinator._event_state(event),  # pre / in / post
            "finished": RoyalFootCoordinator._is_finished(event),
            "clock": _clock_of(event),
            "live_paused": bool(event.get("live_paused")),
            "live_data_at": event.get("live_data_at"),
            "stage_text": _stage_text(event),
            "week": (event.get("week") or {}).get("number"),
            "season": _season_of(
                (event.get("season") or {}).get("year"),
                datetime.fromisoformat(event["date"].replace("Z", "+00:00")),
            ),
            "venue": (comp.get("venue") or {}).get("fullName"),
            "venue_source": (comp.get("venue") or {}).get("source", ""),
            "venue_usual": bool((comp.get("venue") or {}).get("usual")),
            "time_confirmed": not is_placeholder(
                datetime.fromisoformat(event["date"].replace("Z", "+00:00"))),
            "shootout": _shootout_of(event, comp, home, away),
            "home": {
                "id": str(home["team"]["id"]),
                "name": display_name(home["team"]["displayName"]),
                "score": _score_value(home.get("score")),
                "logo": team_logo(home["team"]),
            },
            "away": {
                "id": str(away["team"]["id"]),
                "name": display_name(away["team"]["displayName"]),
                "score": _score_value(away.get("score")),
                "logo": team_logo(away["team"]),
            },
        }
    except (KeyError, IndexError, ValueError, TypeError):
        return None


def result_for(match: dict, team_id: str) -> str | None:
    """V / N / D du point de vue de l'équipe, None si le score est inconnu."""
    hs, as_ = match["home"]["score"], match["away"]["score"]
    if hs is None or as_ is None:
        return None
    mine, theirs = (hs, as_) if match["home"]["id"] == str(team_id) else (as_, hs)
    so = match.get("shootout")
    if mine == theirs and so:
        # Match nul au temps réglementaire : la séance de tirs au but décide
        pm, pt = (so["home"], so["away"]) if match["home"]["id"] == str(team_id) else (so["away"], so["home"])
        if pm != pt:
            return "V" if pm > pt else "D"
    if mine > theirs:
        return "V"
    if mine < theirs:
        return "D"
    return "N"



def form_before(matches: list[dict], team_id: str, before: datetime) -> list[dict]:
    """5 derniers résultats avant une date, du plus ancien au plus récent."""
    out = []
    for m in matches:
        if not m["finished"] or m["kickoff"] >= before:
            continue
        if team_id not in (m["home"]["id"], m["away"]["id"]):
            continue
        at_home = m["home"]["id"] == team_id
        mine, opp = (m["home"], m["away"]) if at_home else (m["away"], m["home"])
        out.append({
            "result": result_for(m, team_id), "score": mine["score"],
            "opponent_score": opp["score"], "at_home": at_home,
            "opponent": opp["name"], "date": m["kickoff"].isoformat(),
        })
    return out[-5:]


_PHOTO_STORE: Store | None = None
_PHOTO_STORE_LOADED = False
_PHOTO_STORE_LOCK = asyncio.Lock()


def _photo_store(hass: HomeAssistant) -> Store:
    """Fichier .storage où sont gardées les photos de joueurs déjà trouvées."""
    global _PHOTO_STORE
    if _PHOTO_STORE is None:
        _PHOTO_STORE = Store(hass, 1, f"{DOMAIN}_player_photos_v2")
    return _PHOTO_STORE


async def _async_load_photo_store(hass: HomeAssistant) -> None:
    global _PHOTO_STORE_LOADED
    async with _PHOTO_STORE_LOCK:
        if _PHOTO_STORE_LOADED:
            return
        _PHOTO_STORE_LOADED = True
        try:
            saved = await _photo_store(hass).async_load()
        except Exception:  # noqa: BLE001
            saved = None
        if isinstance(saved, dict):
            _photos.CREDITS.update(saved.pop("_credits", {}))
            for k, v in saved.items():
                if isinstance(k, str) and isinstance(v, str) and v:
                    _photos.PHOTO_URLS.setdefault(k, v)


class RoyalFootCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Gère les mises à jour de données depuis les sources publiques."""

    def __init__(
        self, hass: HomeAssistant, entry: ConfigEntry, footao: FootaoClient
    ) -> None:
        """Initialise le coordinateur."""
        self.entry = entry
        self.source = None  # fournie par __init__.py
        self.footao = footao
        self.league_id: str = entry.data[CONF_LEAGUE]
        # Équipe favorite ; vide si la compétition est suivie sans favorite (option « Ignorer »)
        self._fixed_team_id: str = entry.data.get(CONF_TEAM_ID) or ""
        self.league_code: str = LEAGUES[self.league_id]["code"]
        self._tv_task: asyncio.Task | None = None
        # Équipe affichée par les capteurs « Sélection » (choisie via l'entité select)
        self.selected_team_id: str = self._fixed_team_id
        self._default_team_name: str = entry.data.get(CONF_TEAM_NAME, "")
        self.leaders: dict[str, Any] = {"scorers": [], "assisters": [], "source": "", "updated": None}
        self._leaders_at: datetime | None = None
        self._leaders_task: asyncio.Task | None = None
        self._raw: tuple | None = None  # dernières données brutes (pour recalculer sans refetch)

        # État de synchronisation exposé comme capteur
        self.sync_status: str = SYNC_STATUS_FETCHING

        # Cache de secours : dernières données connues (TTL 7 jours)
        self._last_known: dict[str, Any] = {}
        self._last_known_at: datetime | None = None

        # Cache du calendrier de l'équipe (rechargé au plus toutes les 30 min)
        self._schedule: dict[str, Any] | None = None

        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_{entry.entry_id}",
            update_interval=timedelta(seconds=SCAN_INTERVAL_DEFAULT),
        )

    @property
    def has_favorite(self) -> bool:
        """Vrai si une équipe favorite est configurée (sinon : compétition seule)."""
        return bool(self._fixed_team_id)

    @property
    def team_id(self) -> str:
        """Équipe « suivie » par les capteurs : la favorite, sinon l'équipe sélectionnée."""
        return self._fixed_team_id or self.selected_team_id

    @property
    def team_name(self) -> str:
        """Nom de l'équipe suivie (favorite ou sélectionnée)."""
        return self._default_team_name if self._fixed_team_id else self.selected_team_name()

    @property
    def tv_eq(self) -> str:
        """Club suivi côté footao.tv (alias de clubs.json, sinon nom affiché)."""
        return self.footao.eq_for_team(self.team_id, self.team_name)

    async def _async_update_data(self) -> dict[str, Any]:
        """Récupère les données et adapte l'intervalle de polling."""
        self.sync_status = SYNC_STATUS_FETCHING
        try:
            standings, events = await self.source.fetch(self._fixed_team_id)
        except aiohttp.ClientResponseError as err:
            if err.status == 429:
                self.sync_status = SYNC_STATUS_RATE_LIMITED
                _LOGGER.warning("Source : quota dépassé (429), utilisation du cache")
                return self._cached_or_raise()
            self.sync_status = SYNC_STATUS_PROVIDER_UNAVAILABLE
            _LOGGER.error("Source : erreur HTTP %s", err.status)
            return self._cached_or_raise()
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            self.sync_status = SYNC_STATUS_PROVIDER_UNAVAILABLE
            _LOGGER.error("Source : erreur réseau %s", err)
            return self._cached_or_raise()

        events = sorted(events, key=lambda e: e.get("date", ""))
        self._raw = (standings, events)
        result = self._compose(standings, events)

        # Met à jour le cache
        self._last_known = result
        self._last_known_at = dt_util.utcnow()
        self.sync_status = SYNC_STATUS_READY

        # Adapte l'intervalle : plus fréquent si match en cours ou aujourd'hui
        self._adjust_poll_interval(result)

        # Chaînes TV : rafraîchies en arrière-plan, sans jamais retarder ni casser le calendrier
        self._schedule_tv_refresh(result["league_matches"])
        # Buteurs et passeurs : idem, en arrière-plan
        self._schedule_leaders_refresh()

        return result

    def _compose(self, standings: dict, events: list[dict]) -> dict[str, Any]:
        """Construit les données exposées ; dépend de l'équipe suivie (favorite ou sélectionnée)."""
        league_matches = sorted(
            (m for m in map(normalize_event, events) if m), key=lambda m: m["kickoff"]
        )
        if self.league_id == LEAGUE_COUPE_DE_FRANCE:
            # Niveau de chaque club (L1, L2, L3, N1, N2, R1…), propre à la Coupe de France
            for m in league_matches:
                for side in ("home", "away"):
                    m[side]["level"] = level_for(m[side]["name"])
        # Forme calculée localement à partir des résultats de la saison
        for m in league_matches:
            for side in ("home", "away"):
                m[side]["form"] = form_before(league_matches, m[side]["id"], m["kickoff"])
        self._ensure_selection(league_matches)  # avant tout calcul lié à l'équipe suivie
        schedule = {"events": [e for e in events if self._involves_team(e)]}
        team_id = str(self.team_id)
        return {
            "standings": standings,
            "schedule": schedule,
            "league_matches": league_matches,
            "team_matches": [
                m for m in league_matches if team_id in (m["home"]["id"], m["away"]["id"])
            ],
            "next_match": self._extract_next_match(schedule),
            "live_match": self._extract_live_match(events),
            "team_form": self._extract_team_form(schedule),
        }

    def _cached_or_raise(self) -> dict[str, Any]:
        """Retourne le cache si récent (7 jours), sinon lève une exception."""
        if self._last_known_at and (
            dt_util.utcnow() - self._last_known_at < timedelta(days=7)
        ):
            _LOGGER.debug("Utilisation des dernières données connues (cache)")
            return self._last_known
        raise UpdateFailed("Aucune donnée disponible et cache expiré")

    def _adjust_poll_interval(self, data: dict[str, Any]) -> None:
        """Adapte l'intervalle de polling selon l'état du match."""
        league_live = not self._fixed_team_id and any(
            m["state"] == "in" for m in data.get("league_matches", [])
        )
        if data.get("live_match") or league_live:
            interval = SCAN_INTERVAL_LIVE
        elif self._match_today(data):
            interval = SCAN_INTERVAL_MATCHDAY
        else:
            interval = SCAN_INTERVAL_DEFAULT

        if self.update_interval != timedelta(seconds=interval):
            self.update_interval = timedelta(seconds=interval)
            _LOGGER.debug("Intervalle de polling → %s s", interval)

    def _match_today(self, data: dict[str, Any]) -> bool:
        """Vérifie si un match a lieu aujourd'hui."""
        next_match = data.get("next_match")
        if not next_match:
            return False
        match_date = next_match.get("date")
        if not match_date:
            return False
        today = dt_util.now().date()
        return dt_util.as_local(match_date).date() == today

    # ──────────────────────────────────────────────────────────────────────────
    # Couleurs
    # ──────────────────────────────────────────────────────────────────────────

    async def async_team_colors(self) -> tuple[str | None, str | None]:
        """Couleurs de l'équipe suivie (si la source les fournit)."""
        return await self.source.team_colors(self.team_id)

    # ──────────────────────────────────────────────────────────────────────────
    # Extraction des données
    # ──────────────────────────────────────────────────────────────────────────

    def _extract_next_match(self, schedule: dict) -> dict | None:
        """Retourne le prochain match de l'équipe (non terminé)."""
        try:
            events = schedule.get("events", [])
            now = dt_util.utcnow()
            upcoming = []
            for event in events:
                date_str = event.get("date")
                if not date_str:
                    continue
                match_date = datetime.fromisoformat(date_str.replace("Z", "+00:00"))
                status = self._event_state(event)
                if status != "post" and match_date >= now:
                    upcoming.append({"date": match_date, "raw": event})
            if not upcoming:
                return None
            upcoming.sort(key=lambda x: x["date"])
            return self._parse_event(upcoming[0]["raw"])
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("Erreur extraction prochain match : %s", err)
            return None

    def _extract_live_match(self, events: list[dict]) -> dict | None:
        """Retourne le match en cours pour cette équipe, si existant."""
        try:
            for event in events:
                state = event.get("status", {}).get("type", {}).get("state", "")
                if state != "in":
                    continue
                for comp in event.get("competitions", []):
                    for comp_team in comp.get("competitors", []):
                        if comp_team.get("team", {}).get("id") == self.team_id:
                            return self._parse_event(event)
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("Erreur extraction match live : %s", err)
        return None

    def _extract_team_form(self, schedule: dict) -> list[str]:
        """Retourne les 5 derniers résultats (W/D/L) de l'équipe."""
        try:
            events = schedule.get("events", [])
            past = []
            for event in events:
                if self._is_finished(event):
                    past.append(event)
            # Trie par date décroissante, prend les 5 derniers
            past.sort(
                key=lambda e: e.get("date", ""),
                reverse=True,
            )
            form = []
            for event in past[:5]:
                result = self._get_team_result(event)
                if result:
                    form.append(result)
            return form
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("Erreur extraction forme : %s", err)
            return []

    @staticmethod
    def _event_state(event: dict) -> str:
        """Statut du match : au niveau de l'événement ou, sinon, de la compétition."""
        state = event.get("status", {}).get("type", {}).get("state", "")
        if state:
            return state
        comps = event.get("competitions") or [{}]
        return comps[0].get("status", {}).get("type", {}).get("state", "")

    @classmethod
    def _is_finished(cls, event: dict) -> bool:
        """Match terminé et réellement joué (hors reporté ou annulé)."""
        if cls._event_state(event) != "post":
            return False
        comps = event.get("competitions") or [{}]
        for status in (event.get("status", {}), comps[0].get("status", {})):
            if status.get("type", {}).get("completed") is False:
                return False
        return True

    def _involves_team(self, event: dict) -> bool:
        """Vrai si l'équipe suivie joue ce match."""
        for comp in event.get("competitions", []):
            for competitor in comp.get("competitors", []):
                if str(competitor.get("team", {}).get("id")) == str(self.team_id):
                    return True
        return False

    @staticmethod
    def _score(competitor: dict) -> int:
        """Score entier, que reçu en texte, en nombre ou en dictionnaire."""
        score = competitor.get("score", 0)
        if isinstance(score, dict):
            score = score.get("value", score.get("displayValue", 0))
        return int(float(score or 0))

    def _get_team_result(self, event: dict) -> str | None:
        """Retourne W, D ou L pour cette équipe dans un match terminé."""
        try:
            for comp in event.get("competitions", []):
                competitors = comp.get("competitors", [])
                mine = next(
                    (c for c in competitors if c.get("team", {}).get("id") == self.team_id),
                    None,
                )
                other = next((c for c in competitors if c is not mine), None)
                if mine is None or other is None:
                    continue
                my_score, other_score = self._score(mine), self._score(other)
                if my_score > other_score:
                    return "W"
                if my_score < other_score:
                    return "L"
                return "D"
        except Exception:  # noqa: BLE001
            pass
        return None

    # ──────────────────────────────────────────────────────────────────────────
    # Chaînes TV (footao.tv)
    # ──────────────────────────────────────────────────────────────────────────

    def _tv_targets(self, league_matches: list[dict]) -> list[str]:
        """Clubs footao à rafraîchir : l'équipe suivie + les équipes de la prochaine journée.

        Pour la journée, seuls les clubs connus de clubs.json sont scrapés (les autres
        n'auraient pas d'alias fiable et multiplieraient les requêtes).
        """
        targets = [self.tv_eq] if self.team_id else []
        if self.selected_team_id and self.selected_team_id != str(self.team_id):
            sel_name = self.selected_team_name()
            if self.footao.knows(self.selected_team_id):
                targets.append(self.footao.eq_for_team(self.selected_team_id, sel_name))
        now = dt_util.utcnow()
        coming = [m for m in league_matches if self._upcoming(m, now)]
        if coming:
            ref = coming[0]["kickoff"]
            for m in coming:
                if m["kickoff"] - ref > timedelta(days=4):
                    break
                for side in ("home", "away"):
                    team = m[side]
                    if self.footao.knows(team["id"]):
                        targets.append(self.footao.eq_for_team(team["id"], team["name"]))
        return list(dict.fromkeys(targets))

    def _schedule_tv_refresh(self, league_matches: list[dict]) -> None:
        """Lance (au plus une fois à la fois) la mise à jour des chaînes en arrière-plan."""
        if not self.entry.data.get("footao", True):
            return
        if self._tv_task is not None and not self._tv_task.done():
            return
        targets = self._tv_targets(league_matches)
        if not targets:
            return
        self._tv_task = self.hass.async_create_background_task(
            self._async_refresh_tv(targets), name=f"{DOMAIN}_tv_{self.entry.entry_id}"
        )

    async def _async_refresh_tv(self, targets: list[str]) -> None:
        try:
            if await self.footao.async_refresh_many(targets):
                self.async_update_listeners()  # les capteurs relisent les nouvelles chaînes
        except Exception:  # noqa: BLE001 - la TV est un bonus : le reste doit continuer
            _LOGGER.exception("Mise à jour des chaînes TV impossible")

    def _schedule_leaders_refresh(self) -> None:
        """Lance (au plus une fois à la fois) la mise à jour des buteurs / passeurs."""
        if not self.source.has_leaders:
            return
        if self._leaders_task is not None and not self._leaders_task.done():
            return
        now = dt_util.utcnow()
        ttl = _LEADERS_TTL if self.leaders["scorers"] else _LEADERS_RETRY
        if self._leaders_at and now - self._leaders_at < ttl:
            return
        self._leaders_at = now
        self._leaders_task = self.hass.async_create_background_task(
            self._async_refresh_leaders(), name=f"{DOMAIN}_leaders_{self.entry.entry_id}"
        )

    async def _async_refresh_leaders(self) -> None:
        today = dt_util.now().date()
        try:
            found = await self.source.leaders(today.year if today.month >= 7 else today.year - 1)
        except Exception as err:  # noqa: BLE001 - bonus : ne doit jamais gêner le reste
            _LOGGER.debug("Buteurs indisponibles : %s", err)
            return
        if found["scorers"] or found["note"]:
            await self._async_publish_leaders(found)

    async def _async_publish_leaders(self, found: dict) -> None:
        """Publie le tableau puis complète les portraits (Wikimedia Commons)."""
        await _async_load_photo_store(self.hass)
        _photos.apply_cached_photos(found)
        local = await self.hass.async_add_executor_job(
            _photos.local_photo_map, self.hass.config.path("www", "royal_foot_tv", "players")
        )
        _photos.apply_local_photos(found, local)
        stamp = dt_util.utcnow().isoformat()

        def publish() -> None:
            self.leaders = {**found, "updated": stamp,
                            "scorers": [dict(r) for r in found["scorers"]],
                            "assisters": [dict(r) for r in found["assisters"]]}
            self.async_update_listeners()

        publish()
        if await _photos.async_enrich_photos(
            async_get_clientsession(self.hass), found, on_progress=publish
        ):
            _photos.apply_local_photos(found, local)
            publish()
            _photo_store(self.hass).async_delay_save(
                lambda: {**_photos.PHOTO_URLS, "_credits": dict(_photos.CREDITS)}, 10
            )

    def tv_for_match(self, match: dict) -> dict[str, Any]:
        """Chaînes TV du match donné, ou {} si footao ne connaît pas CE match.

        On cherche, parmi les matchs footao en cache des deux clubs, celui dont
        l'horaire est proche du coup d'envoi connu : pas besoin de comparer les logos
        ni les noms des adversaires (souvent absents de clubs.json en coupe d'Europe).
        """
        eqs = [
            self.footao.eq_for_team(match[side]["id"], match[side]["name"])
            for side in ("home", "away")
        ]
        return self.footao.tv_for(eqs, match["kickoff"])

    # ──────────────────────────────────────────────────────────────────────────
    # Équipe sélectionnée (clic sur le classement)
    # ──────────────────────────────────────────────────────────────────────────

    def league_teams(self) -> dict[str, str]:
        """Équipes de la compétition : {nom: identifiant}."""
        teams: dict[str, str] = {}
        for m in (self.data or {}).get("league_matches", []):
            for side in ("home", "away"):
                teams[m[side]["name"]] = m[side]["id"]
        if self._default_team_name:
            teams.setdefault(self._default_team_name, str(self.team_id))
        return teams

    def _ensure_selection(self, league_matches: list[dict]) -> None:
        """Garantit qu'une équipe valide est sélectionnée (première par nom si aucune suivie)."""
        teams: dict[str, str] = {}
        for m in league_matches:
            for side in ("home", "away"):
                teams[m[side]["name"]] = m[side]["id"]
        if not teams or self.selected_team_id in teams.values():
            return
        if self._fixed_team_id and self.selected_team_id == self._fixed_team_id:
            return  # l'équipe favorite n'a pas (encore) de match : on la garde
        self.selected_team_id = teams[sorted(teams)[0]]

    def selected_team_name(self) -> str:
        """Nom de l'équipe actuellement sélectionnée."""
        for name, team_id in self.league_teams().items():
            if team_id == str(self.selected_team_id):
                return name
        return self._default_team_name

    @staticmethod
    def _norm(value: str) -> str:
        text = unicodedata.normalize("NFD", str(value).lower())
        return text.encode("ascii", "ignore").decode("ascii").strip()

    def select_team(self, name: str) -> bool:
        """Sélectionne une équipe par son nom ; False si elle n'existe pas dans la compétition."""
        teams = self.league_teams()
        team_id = teams.get(name)
        if team_id is None:
            wanted = self._norm(name)
            team_id = next((i for n, i in teams.items() if self._norm(n) == wanted), None)
        if team_id is None:
            return False
        self.selected_team_id = team_id
        # Chaîne TV de l'équipe choisie : on met son cache footao à jour si besoin
        self._schedule_tv_refresh((self.data or {}).get("league_matches", []))
        if not self._fixed_team_id and self._raw is not None:
            # Sans favorite, l'équipe suivie change : on recalcule tout depuis les données de la source
            result = self._compose(*self._raw)
            self._last_known = result
            self.async_set_updated_data(result)
        else:
            self.async_update_listeners()
        return True

    def _matches_of(self, team_id: str) -> list[dict]:
        """Matchs de la compétition d'une équipe, du plus ancien au plus récent."""
        team_id = str(team_id)
        if team_id == str(self.team_id):
            return (self.data or {}).get("team_matches", [])
        return [
            m
            for m in (self.data or {}).get("league_matches", [])
            if team_id in (m["home"]["id"], m["away"]["id"])
        ]

    def card_next_match_for(self, team_id: str) -> dict | None:
        """Prochain match (à venir ou en cours) d'une équipe de la compétition."""
        now = dt_util.utcnow()
        for m in self._matches_of(team_id):
            if self._upcoming(m, now):
                return m
        return None

    def card_last_matches_for(self, team_id: str, count: int = 5) -> list[dict]:
        """Derniers matchs terminés d'une équipe (du plus ancien au plus récent)."""
        done = [m for m in self._matches_of(team_id) if m["finished"]]
        return done[-count:]

    # ──────────────────────────────────────────────────────────────────────────
    # Données au format des cartes Lovelace
    # ──────────────────────────────────────────────────────────────────────────

    @staticmethod
    def _upcoming(match: dict, now: datetime) -> bool:
        """Match à venir ou en cours (un match « pre » vieux de plus de 3 h est ignoré)."""
        return match["state"] == "in" or (
            match["state"] == "pre" and match["kickoff"] >= now - timedelta(hours=3)
        )

    def card_next_match(self) -> dict | None:
        """Prochain match (à venir ou en cours) de l'équipe."""
        now = dt_util.utcnow()
        for m in (self.data or {}).get("team_matches", []):
            if self._upcoming(m, now):
                return m
        return None

    def card_last_matches(self, count: int = 5) -> list[dict]:
        """Derniers matchs terminés de l'équipe (du plus ancien au plus récent)."""
        done = [m for m in (self.data or {}).get("team_matches", []) if m["finished"]]
        return done[-count:]

    def card_matchday(self) -> tuple[list[dict], list[dict]]:
        """(derniers résultats, prochaine journée) de la ligue.

        La source ne donne pas toujours le numéro de journée : on regroupe les matchs
        joués dans les 4 jours avant le dernier match terminé, et les matchs à
        venir dans les 4 jours après le prochain match.
        """
        matches = (self.data or {}).get("league_matches", [])
        now = dt_util.utcnow()
        done = [m for m in matches if m["finished"]]
        coming = [m for m in matches if self._upcoming(m, now)]
        results, upcoming = [], []
        if done:
            ref = done[-1]["kickoff"]
            results = [m for m in done if ref - m["kickoff"] <= timedelta(days=4)]
        if coming:
            ref = coming[0]["kickoff"]
            upcoming = [m for m in coming if m["kickoff"] - ref <= timedelta(days=4)]
        return results, upcoming

    def card_matchdays(self, back: int = 8, ahead: int = 8) -> tuple[list[list[dict]], int]:
        """Journées de la ligue (groupes de matchs sur 4 jours) et index de la journée en cours.

        La journée en cours est la première qui compte encore un match à jouer ou en
        cours ; à défaut, la dernière jouée. On garde `back` journées passées et
        `ahead` journées à venir autour d'elle.
        """
        matches = (self.data or {}).get("league_matches", [])
        groups: list[list[dict]] = []
        for m in matches:
            if groups and m["kickoff"] - groups[-1][0]["kickoff"] <= timedelta(days=4):
                groups[-1].append(m)
            else:
                groups.append([m])
        if not groups:
            return [], 0
        floor = dt_util.utcnow() - timedelta(hours=4)
        cur = next(
            (
                i for i, g in enumerate(groups)
                if any(not m["finished"] and m["kickoff"] >= floor for m in g)
            ),
            len(groups) - 1,
        )
        lo = max(0, cur - back)
        return groups[lo : cur + ahead + 1], cur - lo

    def card_rounds(self) -> tuple[dict | None, dict | None]:
        """Étape de la compétition pour (derniers résultats, prochaine journée)."""
        results, upcoming = self.card_matchday()
        return self._round_of(results), self._round_of(upcoming)

    def _round_of(self, group: list[dict]) -> dict | None:
        """Étape d'un groupe de matchs : journée « n sur total » ou phase éliminatoire."""
        if not group:
            return None
        cfg = LEAGUES[self.league_id]
        is_cup = cfg.get("standings") is False
        keys = Counter(parse_stage(m.get("stage_text", "")) for m in group)
        (key, num), _ = keys.most_common(1)[0]
        if key and key != "league":
            if key == "round":
                return {"kind": "stage", "stage": "round", "number": num}
            return {"kind": "stage", "stage": key}
        if is_cup:
            return None
        total = cfg.get("rounds")
        number = self._matchday_number(group)
        if not number:
            return None
        if total and number > total:
            if cfg.get("country") == "UEFA":
                return None  # au-delà de la phase de classement : phase inconnue
            total = None  # ex. play-offs de fin de saison
        return {
            "kind": "matchday",
            "number": number,
            "total": total,
            "europe": cfg.get("country") == "UEFA",
        }

    def _matchday_number(self, group: list[dict]) -> int | None:
        """Numéro de journée : donné par la source, sinon nombre de matchs déjà joués par les équipes."""
        weeks = Counter(m.get("week") for m in group if m.get("week"))
        if weeks:
            return int(weeks.most_common(1)[0][0])
        season = group[0].get("season")
        per_team: dict[str, list[dict]] = {}
        for m in (self.data or {}).get("league_matches", []):
            if m.get("season") != season:
                continue
            if parse_stage(m.get("stage_text", ""))[0] not in (None, "league"):
                continue
            for side in ("home", "away"):
                per_team.setdefault(m[side]["id"], []).append(m)
        ranks: Counter = Counter()
        for m in group:
            for side in ("home", "away"):
                for idx, g in enumerate(per_team.get(m[side]["id"], []), 1):
                    if g["id"] == m["id"]:
                        ranks[idx] += 1
        return ranks.most_common(1)[0][0] if ranks else None

    def _parse_event(self, event: dict) -> dict:
        """Normalise un événement en dict utilisable par les capteurs."""
        try:
            comp = event.get("competitions", [{}])[0]
            competitors = comp.get("competitors", [{}, {}])
            home = next((c for c in competitors if c.get("homeAway") == "home"), competitors[0])
            away = next((c for c in competitors if c.get("homeAway") == "away"), competitors[-1])
            date_str = event.get("date", "")
            match_date = datetime.fromisoformat(date_str.replace("Z", "+00:00")) if date_str else None
            return {
                "id": event.get("id"),
                "date": match_date,
                "home_team": display_name(home.get("team", {}).get("displayName", "")),
                "home_team_logo": home.get("team", {}).get("logo", ""),
                "home_score": home.get("score", ""),
                "away_team": display_name(away.get("team", {}).get("displayName", "")),
                "away_team_logo": away.get("team", {}).get("logo", ""),
                "away_score": away.get("score", ""),
                "status": event.get("status", {}).get("type", {}).get("description", ""),
                "venue": comp.get("venue", {}).get("fullName", ""),
                "matchday": event.get("week", {}).get("number", ""),
            }
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("Erreur parsing event : %s", err)
            return {"id": event.get("id"), "raw": event}