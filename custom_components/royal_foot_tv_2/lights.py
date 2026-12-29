"""Effets lumineux les jours de match (Philips Hue, Ambilight, toute entité light)."""
from __future__ import annotations

import asyncio
from datetime import timedelta
import logging

import aiohttp

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.event import async_track_point_in_time
from homeassistant.util import dt as dt_util

from .const import (
    CONF_LIGHT_GOAL,
    CONF_LIGHT_KICKOFF,
    CONF_LIGHT_PREMATCH,
    CONF_LIGHT_RESTORE,
    CONF_LIGHTS,
)
from .coordinator import RoyalFootCoordinator

_LOGGER = logging.getLogger(__name__)

WHITE = (255, 255, 255)


def _rgb(value: str | None) -> tuple[int, int, int] | None:
    try:
        h = value.lstrip("#")
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    except (AttributeError, ValueError):
        return None


def _lum(c: tuple[int, int, int]) -> float:
    return 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2]


def _palette(primary: str | None, alt: str | None):
    """Couleur principale + couleur de flash (une lampe ne rend pas bien le noir)."""
    p, a = _rgb(primary), _rgb(alt)
    if p is None or _lum(p) < 40:
        p = a if a is not None and _lum(a) >= 40 else WHITE
    if a is None or a == p:
        a = WHITE
    return p, a


def _int(value) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


class LightManager:
    """Habille les lampes aux couleurs de l'équipe : avant-match, coup d'envoi, buts."""

    def __init__(
        self, hass: HomeAssistant, entry: ConfigEntry, coordinator: RoyalFootCoordinator
    ) -> None:
        self.hass = hass
        self.entry = entry
        self.coordinator = coordinator
        # Une scène par entrée : deux équipes suivies ne s'écrasent pas la sauvegarde
        self._scene_id = f"royal_foot_tv_2_avant_match_{entry.entry_id.lower()}"
        self._colors: tuple = (WHITE, WHITE)
        self._scores: dict[str, tuple[int, int]] = {}
        self._active: dict | None = None  # {"id": match, "live": bool}
        self._snapshot_taken = False
        self._flashing = False
        self._triggers: list = []
        self._failsafe = None
        self._unsub = None

    # ------------------------------------------------------------- options
    @property
    def lights(self) -> list[str]:
        return self.entry.options.get(CONF_LIGHTS) or []

    def _opt(self, key: str, default):
        return self.entry.options.get(key, default)

    # ---------------------------------------------------------- cycle de vie
    async def async_start(self) -> None:
        if not self.lights:
            return
        try:
            main, alt = await self.coordinator.async_team_colors()
            self._colors = _palette(main, alt)
        except (aiohttp.ClientError, asyncio.TimeoutError, KeyError, IndexError, TypeError):
            _LOGGER.warning("Couleurs de l'équipe indisponibles, lampes en blanc")
        self._unsub = self.coordinator.async_add_listener(self._on_update)
        self._on_update()

    @callback
    def stop(self) -> None:
        if self._unsub:
            self._unsub()
            self._unsub = None
        self._cancel_triggers()
        if self._failsafe:
            self._failsafe()
            self._failsafe = None

    def _cancel_triggers(self) -> None:
        for unsub in self._triggers:
            unsub()
        self._triggers = []

    # ------------------------------------------------------ données du match
    @callback
    def _on_update(self) -> None:
        self._cancel_triggers()
        now = dt_util.utcnow()
        team_id = str(self.coordinator.team_id)
        live: list[dict] = []
        upcoming: list[dict] = []
        for m in (self.coordinator.data or {}).get("team_matches", []):
            if m["state"] == "in":
                live.append(m)
            elif m["state"] == "pre" and m["kickoff"] > now:
                upcoming.append(m)

        # Buts de l'équipe suivie
        old, new = self._scores, {}
        for m in live:
            score = (_int(m["home"]["score"]), _int(m["away"]["score"]))
            new[m["id"]] = score
            prev = old.get(m["id"])
            side = 0 if m["home"]["id"] == team_id else 1
            if prev is not None and score[side] > prev[side] and self._opt(CONF_LIGHT_GOAL, True):
                self.hass.async_create_task(self._flash())
        self._scores = new

        # Coup d'envoi / fin de match
        if live:
            m = live[0]
            if self._active and self._active["id"] == m["id"]:
                self._active["live"] = True
            elif self._opt(CONF_LIGHT_KICKOFF, True):
                self.hass.async_create_task(self._begin(m, True))
        elif self._active and self._active["live"]:
            self.hass.async_create_task(self._finish())

        # Déclencheurs du prochain match : ambiance avant-match + rafraîchissement au coup d'envoi
        minutes = _int(self._opt(CONF_LIGHT_PREMATCH, 0))
        for m in upcoming[:1]:
            for delay in (timedelta(seconds=30), timedelta(minutes=2)):
                self._triggers.append(
                    async_track_point_in_time(
                        self.hass, self._refresh_cb, m["kickoff"] + delay
                    )
                )
            start = m["kickoff"] - timedelta(minutes=minutes)
            if minutes > 0 and start > now:
                self._triggers.append(
                    async_track_point_in_time(self.hass, self._prematch_cb(m), start)
                )

    @callback
    def _refresh_cb(self, _now) -> None:
        self.hass.async_create_task(self.coordinator.async_request_refresh())

    def _prematch_cb(self, match: dict):
        @callback
        def _cb(_now) -> None:
            self.hass.async_create_task(self._begin(match, False))

        return _cb

    @callback
    def _failsafe_cb(self, _now) -> None:
        self.hass.async_create_task(self._finish())

    # ------------------------------------------------------------ effets
    async def _begin(self, match: dict, live: bool) -> None:
        if self._active is None:
            await self._snapshot()
        self._active = {"id": match["id"], "live": live}
        await self._set(self._colors[0])
        # Sécurité : on rend les lampes 3 h après le coup d'envoi quoi qu'il arrive
        if self._failsafe:
            self._failsafe()
        self._failsafe = async_track_point_in_time(
            self.hass, self._failsafe_cb, match["kickoff"] + timedelta(hours=3)
        )

    async def _finish(self) -> None:
        if self._active is None:
            return
        self._active = None
        if self._failsafe:
            self._failsafe()
            self._failsafe = None
        await self._restore()

    async def _flash(self) -> None:
        if self._flashing:
            return
        self._flashing = True
        try:
            temporary = self._active is None
            if temporary:
                await self._snapshot()
            main, alt = self._colors
            for _ in range(3):
                await self._set(alt)
                await asyncio.sleep(0.7)
                await self._set(main)
                await asyncio.sleep(0.7)
            if temporary:
                await self._restore()
        finally:
            self._flashing = False

    async def _set(self, rgb: tuple[int, int, int]) -> None:
        await self._call(
            "light",
            "turn_on",
            {"entity_id": self.lights, "rgb_color": list(rgb), "brightness": 255},
        )

    async def _snapshot(self) -> None:
        if not self._opt(CONF_LIGHT_RESTORE, True):
            return
        self._snapshot_taken = await self._call(
            "scene",
            "create",
            {"scene_id": self._scene_id, "snapshot_entities": self.lights},
        )

    async def _restore(self) -> None:
        if self._opt(CONF_LIGHT_RESTORE, True) and self._snapshot_taken:
            await self._call(
                "scene", "turn_on", {"entity_id": f"scene.{self._scene_id}"}
            )
        self._snapshot_taken = False

    async def _call(self, domain: str, service: str, data: dict) -> bool:
        try:
            await self.hass.services.async_call(domain, service, data, blocking=True)
            return True
        except Exception as err:  # noqa: BLE001 - une lampe en panne ne doit rien casser
            _LOGGER.warning("Lumières : %s.%s a échoué (%s)", domain, service, err)
            return False