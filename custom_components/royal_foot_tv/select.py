"""Entité select : équipe affichée par les capteurs « Sélection » (clic sur le classement)."""
from __future__ import annotations

import logging

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_TEAM_NAME, DOMAIN, LEAGUES, device_name
from .coordinator import RoyalFootCoordinator

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Crée l'entité de sélection d'équipe pour cette entrée."""
    coordinator: RoyalFootCoordinator = hass.data[DOMAIN][entry.entry_id]
    if LEAGUES.get(entry.data.get("league", ""), {}).get("standings", True) is False:
        # Coupe à élimination directe : pas de classement, donc pas d'équipe à sélectionner
        registry = er.async_get(hass)
        ent_id = registry.async_get_entity_id("select", DOMAIN, f"{entry.entry_id}_selected_team")
        if ent_id:
            registry.async_remove(ent_id)
        return
    league_name = LEAGUES.get(entry.data.get("league", ""), {}).get("name", "")
    team_name = entry.data[CONF_TEAM_NAME] or league_name
    async_add_entities([RoyalFootTeamSelect(coordinator, entry, team_name)])


class RoyalFootTeamSelect(CoordinatorEntity[RoyalFootCoordinator], SelectEntity, RestoreEntity):
    """Liste des équipes de la compétition ; le choix survit aux redémarrages."""

    _attr_icon = "mdi:shield-star"

    def __init__(self, coordinator, entry, team_name) -> None:
        super().__init__(coordinator)
        league_name = LEAGUES.get(entry.data.get("league", ""), {}).get("name", "")
        self._team_name = team_name
        self._attr_unique_id = f"{entry.entry_id}_selected_team"
        self._attr_name = f"{league_name} — Équipe sélectionnée"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=device_name(team_name),
            manufacturer="Royal Foot TV",
            model=league_name,
        )

    @property
    def options(self) -> list[str]:
        names = sorted(self.coordinator.league_teams())
        return names or []

    @property
    def current_option(self) -> str | None:
        return self.coordinator.selected_team_name() or None

    async def async_added_to_hass(self) -> None:
        """Rétablit la dernière équipe choisie."""
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        if last and last.state not in (None, "unknown", "unavailable"):
            if not self.coordinator.select_team(last.state):
                _LOGGER.debug("Équipe %s introuvable, équipe suivie conservée", last.state)

    async def async_select_option(self, option: str) -> None:
        if not self.coordinator.select_team(option):
            _LOGGER.warning("Équipe inconnue pour cette compétition : %s", option)
