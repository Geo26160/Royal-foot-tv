"""Commande WebSocket : photos des joueurs pour les compositions d'équipe (même recherche que les buteurs)."""
from __future__ import annotations

import asyncio
import logging
from collections import OrderedDict

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from . import photos as _l
from .const import DOMAIN
from .coordinator import _async_load_photo_store, _photo_store

_LOGGER = logging.getLogger(__name__)
_QUEUE: "OrderedDict[str, tuple[str, str]]" = OrderedDict()
_STATE: dict = {"task": None}
_MAX_PLAYERS = 60


async def _worker(hass: HomeAssistant) -> None:
    """Cherche une à une les photos en attente (Wikimedia), dans l'ordre demandé."""
    session = async_get_clientsession(hass)
    failures = 0
    while _QUEUE:
        key, (name, team) = next(iter(_QUEUE.items()))
        try:
            photo = await _l.async_find_photo(session, name, team)
        except Exception:  # noqa: BLE001
            _LOGGER.debug("Photo %s : recherche impossible", name, exc_info=True)
            photo = None
        if photo is None:
            failures += 1
            if failures >= 4:  # services en panne : on arrête, la carte réessaiera plus tard
                _QUEUE.clear()
                break
            _QUEUE.pop(key, None)
            continue
        failures = 0
        _QUEUE.pop(key, None)
        if photo:
            _LOGGER.debug("Photo de %s trouvée pour une composition", name)
            _photo_store(hass).async_delay_save(lambda: {**_l.PHOTO_URLS, "_credits": dict(_l.CREDITS)}, 10)


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/player_photos",
        vol.Required("players"): [vol.Schema({vol.Required("name"): str, vol.Optional("team"): str})],
    }
)
@websocket_api.async_response
async def ws_player_photos(hass: HomeAssistant, connection, msg) -> None:
    """Retourne les photos connues ; cherche les autres en arrière-plan (la carte redemande)."""
    await _async_load_photo_store(hass)
    local = await hass.async_add_executor_job(
        _l.local_photo_map, hass.config.path("www", "royal_foot_tv_2", "players")
    )
    photos: dict[str, str] = {}
    pending: list[str] = []
    for p in msg["players"][:_MAX_PLAYERS]:
        name = p["name"].strip()
        team = p.get("team", "")
        key = _l.photo_key(name, team)
        if not _l._norm(name):
            continue
        url = local.get(_l._norm(name)) or _l.PHOTO_URLS.get(key)
        if url:
            photos[name] = url
        elif _l.is_known_without_photo(name, team):
            photos[name] = ""
        else:
            pending.append(name)
            _QUEUE.setdefault(key, (name, team))
    task = _STATE["task"]
    if pending and (task is None or task.done()):
        _STATE["task"] = hass.async_create_background_task(_worker(hass), name=f"{DOMAIN}_photo_worker")
    reasons = {
        p["name"].strip(): _l.WIKI_REASONS[_l.photo_key(p["name"].strip(), p.get("team", ""))]
        for p in msg["players"][:_MAX_PLAYERS]
        if _l.photo_key(p["name"].strip(), p.get("team", "")) in _l.WIKI_REASONS
    }
    connection.send_result(msg["id"], {"photos": photos, "pending": pending, "reasons": reasons,
                                    "credits": {n: _l.CREDITS[u] for n, u in photos.items() if u in _l.CREDITS}})


def async_register_photos_api(hass: HomeAssistant) -> None:
    """Enregistre la commande une seule fois."""
    key = f"{DOMAIN}_photos_ws"
    if not hass.data.get(key):
        hass.data[key] = True
        websocket_api.async_register_command(hass, ws_player_photos)
