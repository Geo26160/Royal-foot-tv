"""Intégration Royal Foot TV pour Home Assistant (calendrier, résultats + chaînes TV footao.tv)."""
from __future__ import annotations

import logging
from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .migrate import import_v2
from .const import CARDS_URL, CARDS_VERSION, DOMAIN, FOOTAO_DATA_KEY
from .coordinator import RoyalFootCoordinator
from .events import EventManager
from .footao import FootaoClient
from .lights import LightManager
from .photos_api import async_register_photos_api
from .sources import club, make_source
from .ws import async_register as async_register_ws
from .reminders import ReminderManager

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
    Platform.CALENDAR,
    Platform.SELECT,
]


async def _async_register_cards(hass: HomeAssistant) -> None:
    """Sert le fichier JS des cartes et le charge automatiquement dans l'interface."""
    key = f"{DOMAIN}_frontend"
    if hass.data.get(key):
        return
    hass.data[key] = True

    path = Path(__file__).parent / "frontend" / "royal-foot-tv-cards.js"
    try:
        await hass.http.async_register_static_paths(
            [StaticPathConfig(CARDS_URL, str(path), False)]
        )
    except RuntimeError:
        _LOGGER.debug("Chemin statique %s déjà enregistré", CARDS_URL)
        return

    # La date de modification du fichier est ajoutée à l'adresse : l'app mobile recharge
    # ainsi automatiquement le JS dès qu'il change (sinon elle garde l'ancienne copie en cache).
    st = await hass.async_add_executor_job(path.stat)
    add_extra_js_url(hass, f"{CARDS_URL}?v={CARDS_VERSION}-{int(st.st_mtime)}")


async def _async_get_footao(hass: HomeAssistant) -> FootaoClient:
    """Client footao.tv partagé par toutes les entrées (un seul cache, un seul scrape)."""
    client: FootaoClient | None = hass.data.get(FOOTAO_DATA_KEY)
    if client is None:
        client = FootaoClient(hass)
        hass.data[FOOTAO_DATA_KEY] = client
    await client.async_load_clubs()
    return client


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Initialise une entrée compétition ou l'entrée de gestion générale."""
    if entry.data.get("management_only"):
        _LOGGER.debug("Entrée de gestion générale Royal Foot TV chargée")
        return True

    try:
        await hass.async_add_executor_job(import_v2, hass.config.config_dir)
    except (OSError, ValueError) as err:
        _LOGGER.warning("Reprise des données de la version 2 impossible : %s", err)
    await _async_register_cards(hass)
    footao = await _async_get_footao(hass)
    coordinator = RoyalFootCoordinator(hass, entry, footao)
    coordinator.source = make_source(hass, entry.data)
    async_register_ws(hass)
    async_register_photos_api(hass)
    # Les noms des clubs ont changé : l'identifiant de l'équipe suivie suit
    team = entry.data.get("team_name")
    if team and entry.data.get("team_id"):
        new = club(team)
        if new["id"] != entry.data["team_id"]:
            hass.config_entries.async_update_entry(
                entry, data={**entry.data, "team_id": new["id"], "team_name": new["displayName"]})
            coordinator = RoyalFootCoordinator(hass, entry, footao)
            coordinator.source = make_source(hass, entry.data)
    await coordinator.async_config_entry_first_refresh()

    # Rappels, événements et lumières concernent l'équipe favorite : ignorés si « Ignorer »
    # (sinon, changer d'équipe sélectionnée déclencherait de fausses alertes)
    if coordinator.has_favorite:
        # Rappels avant match : actifs seulement si un service de notification est choisi
        reminders = ReminderManager(hass, entry, coordinator)
        reminders.reschedule()
        entry.async_on_unload(coordinator.async_add_listener(reminders.reschedule))
        entry.async_on_unload(reminders.cancel)

        # Événements de match (coup d'envoi, but, fin) + notifications si activées dans les options
        events = EventManager(hass, entry, coordinator)
        events.start()
        entry.async_on_unload(events.stop)

        # Effets lumineux (Hue, Ambilight...) : actifs seulement si des lampes sont choisies
        lights = LightManager(hass, entry, coordinator)
        await lights.async_start()
        entry.async_on_unload(lights.stop)

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(async_update_options))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Décharge l'intégration."""
    if entry.data.get("management_only"):
        return True
    if unload_ok := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        coordinator = hass.data[DOMAIN].pop(entry.entry_id)
        task = getattr(coordinator, "_leaders_task", None)
        if task is not None and not task.done():
            task.cancel()
    return unload_ok


async def async_update_options(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Recharge l'intégration quand les options changent."""
    await hass.config_entries.async_reload(entry.entry_id)
