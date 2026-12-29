"""Rappels avant match : notification envoyée avant le coup d'envoi du prochain match."""
from __future__ import annotations

from datetime import timedelta
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.event import async_track_point_in_time
from homeassistant.util import dt as dt_util

from .const import (
    CONF_MESSAGE,
    CONF_NOTIFY_SERVICE,
    CONF_REMINDER_MINUTES,
    DEFAULT_MESSAGE,
    DEFAULT_REMINDER_MINUTES,
    LEAGUES,
)
from .coordinator import RoyalFootCoordinator

_LOGGER = logging.getLogger(__name__)


class ReminderManager:
    """Planifie une notification avant le prochain match de l'équipe suivie."""

    def __init__(
        self, hass: HomeAssistant, entry: ConfigEntry, coordinator: RoyalFootCoordinator
    ) -> None:
        self.hass = hass
        self.entry = entry
        self.coordinator = coordinator
        self._unsub = None

    @callback
    def reschedule(self) -> None:
        """Annule puis recrée le rappel (appelé à chaque mise à jour des données)."""
        self.cancel()
        service = self.entry.options.get(CONF_NOTIFY_SERVICE)
        if not service:
            return  # rappels désactivés tant qu'aucun service n'est choisi
        try:
            minutes = int(float(self.entry.options.get(CONF_REMINDER_MINUTES, DEFAULT_REMINDER_MINUTES)))
        except (TypeError, ValueError):
            minutes = DEFAULT_REMINDER_MINUTES

        match = self.coordinator.card_next_match()
        if not match or match["state"] != "pre" or not match.get("time_confirmed", True):
            return
        fire_at = match["kickoff"] - timedelta(minutes=minutes)
        if fire_at <= dt_util.utcnow():
            return
        self._unsub = async_track_point_in_time(
            self.hass, self._make_job(service, minutes, match), fire_at
        )

    def _make_job(self, service: str, minutes: int, match: dict):
        league = LEAGUES.get(self.entry.data.get("league", ""), {}).get("name", "")

        async def _fire(_now) -> None:
            template = self.entry.options.get(CONF_MESSAGE) or DEFAULT_MESSAGE
            values = {
                "home": match["home"]["name"],
                "away": match["away"]["name"],
                "time": dt_util.as_local(match["kickoff"]).strftime("%H:%M"),
                "minutes": minutes,
                "venue": match["venue"] or "",
                "league": league,
            }
            try:
                message = template.format(**values)
            except (KeyError, IndexError, ValueError):
                message = DEFAULT_MESSAGE.format(**values)  # texte perso invalide
            try:
                await self.hass.services.async_call(
                    "notify",
                    service,
                    {"title": values["league"], "message": message},
                    blocking=False,
                )
            except Exception:  # noqa: BLE001
                _LOGGER.exception("Échec de l'envoi du rappel via notify.%s", service)

        return _fire

    @callback
    def cancel(self) -> None:
        """Annule le rappel planifié."""
        if self._unsub:
            self._unsub()
            self._unsub = None