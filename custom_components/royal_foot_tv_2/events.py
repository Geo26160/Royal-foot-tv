"""Événements de match (coup d'envoi, but, fin de match) et notifications associées.

Chaque changement observé sur les matchs de l'équipe suivie déclenche un événement
Home Assistant (utilisable dans n'importe quelle automatisation) et, si les options
sont activées, une notification (hors plage de silence).
"""
from __future__ import annotations

from datetime import datetime, time
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.util import dt as dt_util

from .const import (
    CONF_NOTIFY_GOAL,
    CONF_NOTIFY_KICKOFF,
    CONF_NOTIFY_MATCH_END,
    CONF_NOTIFY_SERVICE,
    CONF_SILENCE_END,
    CONF_SILENCE_START,
    EVENT_GOAL,
    EVENT_KICKOFF,
    EVENT_MATCH_FINISHED,
    LEAGUES,
)
from .coordinator import RoyalFootCoordinator, result_for

_LOGGER = logging.getLogger(__name__)

_RANK = {"pre": 0, "in": 1, "post": 2}
_RESULT = {"V": "win", "N": "draw", "D": "loss"}


def _int(value) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def parse_time(value) -> time | None:
    """Heure « HH:MM » ou « HH:MM:SS » ; None si absente ou invalide."""
    if not value:
        return None
    for fmt in ("%H:%M:%S", "%H:%M"):
        try:
            return datetime.strptime(str(value), fmt).time()
        except ValueError:
            continue
    return None


def in_silence(now: time, start: time | None, end: time | None) -> bool:
    """Vrai si « now » est dans la plage de silence (qui peut passer minuit)."""
    if start is None or end is None or start == end:
        return False
    if start < end:
        return start <= now < end
    return now >= start or now < end


class EventManager:
    """Détecte coup d'envoi, buts et fin de match, puis envoie événements et notifications."""

    def __init__(
        self, hass: HomeAssistant, entry: ConfigEntry, coordinator: RoyalFootCoordinator
    ) -> None:
        self.hass = hass
        self.entry = entry
        self.coordinator = coordinator
        self._team_name = entry.data.get("team_name", "")
        self._league = LEAGUES.get(entry.data.get("league", ""), {}).get("name", "")
        self._seen: dict[str, dict] = {}  # id du match -> dernier état observé
        self._baselined = False
        self._unsub = None

    # ---------------------------------------------------------- cycle de vie
    def start(self) -> None:
        self._unsub = self.coordinator.async_add_listener(self._on_update)
        self._on_update()  # état de départ : rien n'est signalé pour ce qui s'est déjà passé

    @callback
    def stop(self) -> None:
        if self._unsub:
            self._unsub()
            self._unsub = None

    # ------------------------------------------------------------ détection
    @callback
    def _on_update(self) -> None:
        matches = (self.coordinator.data or {}).get("team_matches")
        if matches is None:
            return
        first, self._baselined = not self._baselined, True
        for m in matches:
            cur = {
                "state": m["state"],
                "score": (_int(m["home"]["score"]), _int(m["away"]["score"])),
                "finished": m["finished"],
            }
            prev = self._seen.get(m["id"])
            if prev is not None and _RANK.get(cur["state"], 0) < _RANK.get(prev["state"], 0):
                continue  # donnée en retard (cache) : on garde la dernière observation fiable
            self._seen[m["id"]] = cur
            if not first and prev is not None:
                self._compare(m, prev, cur)

    def _compare(self, m: dict, prev: dict, cur: dict) -> None:
        if prev["state"] == "pre" and cur["state"] == "in":
            self._kickoff(m, cur["score"])
        if cur["state"] in ("in", "post"):
            home, away = (0, 0) if prev["state"] == "pre" else prev["score"]
            for _ in range(max(0, cur["score"][0] - home)):
                home += 1
                self._goal(m, "home", (home, away))
            for _ in range(max(0, cur["score"][1] - away)):
                away += 1
                self._goal(m, "away", (home, away))
        if prev["state"] != "post" and cur["finished"]:
            self._finished(m, cur["score"])

    # ------------------------------------------------------------- événements
    def _data(self, m: dict, score: tuple[int, int]) -> dict:
        team_id = str(self.coordinator.team_id)
        at_home = m["home"]["id"] == team_id
        opponent = m["away"] if at_home else m["home"]
        return {
            "entry_id": self.entry.entry_id,
            "team": self._team_name,
            "team_id": team_id,
            "competition": self._league,
            "match_id": m["id"],
            "home_team": m["home"]["name"],
            "away_team": m["away"]["name"],
            "home_score": score[0],
            "away_score": score[1],
            "kickoff": m["kickoff"].isoformat(),
            "venue": m["venue"],
            "at_home": at_home,
            "opponent": opponent["name"],
        }

    def _kickoff(self, m: dict, score: tuple[int, int]) -> None:
        data = self._data(m, score)
        self.hass.bus.async_fire(EVENT_KICKOFF, data)
        self._notify(
            CONF_NOTIFY_KICKOFF,
            "⚽ Coup d'envoi",
            f"{data['home_team']} – {data['away_team']}",
        )

    def _goal(self, m: dict, side: str, score: tuple[int, int]) -> None:
        data = self._data(m, score)
        scoring = m[side]
        data["scoring_team"] = scoring["name"]
        data["for_team"] = scoring["id"] == str(self.coordinator.team_id)
        self.hass.bus.async_fire(EVENT_GOAL, data)
        title = "⚽ BUT !" if data["for_team"] else f"⚽ But de {scoring['name']}"
        self._notify(
            CONF_NOTIFY_GOAL,
            title,
            f"{data['home_team']} {score[0]}-{score[1]} {data['away_team']}",
        )

    def _finished(self, m: dict, score: tuple[int, int]) -> None:
        data = self._data(m, score)
        data["result"] = _RESULT.get(result_for(m, self.coordinator.team_id) or "")
        self.hass.bus.async_fire(EVENT_MATCH_FINISHED, data)
        self._notify(
            CONF_NOTIFY_MATCH_END,
            f"Match terminé · {self._league}",
            f"{data['home_team']} {score[0]}-{score[1]} {data['away_team']}",
        )

    # ----------------------------------------------------------- notifications
    def _notify(self, option: str, title: str, message: str) -> None:
        opts = self.entry.options
        service = opts.get(CONF_NOTIFY_SERVICE)
        if not service or not opts.get(option, False):
            return
        start = parse_time(opts.get(CONF_SILENCE_START))
        end = parse_time(opts.get(CONF_SILENCE_END))
        if in_silence(dt_util.now().time(), start, end):
            return
        self.hass.async_create_task(
            self._send(service, {"title": title, "message": message})
        )

    async def _send(self, service: str, payload: dict) -> None:
        try:
            await self.hass.services.async_call(
                "notify", service, payload, blocking=False
            )
        except Exception:  # noqa: BLE001
            _LOGGER.exception("Échec de l'envoi de la notification via notify.%s", service)