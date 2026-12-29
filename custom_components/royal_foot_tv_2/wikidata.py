"""Stade habituel d'un club d'après Wikidata (données CC0), pour tous les pays."""
from __future__ import annotations

import asyncio
import logging
import time

import aiohttp

from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store

from . import registry
from .wikipedia import USER_AGENT

_LOGGER = logging.getLogger(__name__)
API = "https://www.wikidata.org/w/api.php"
# instance de : club de football, club omnisports
FILTER = "haswbstatement:P31=Q476028|P31=Q847017 haswbstatement:P115"
EXCLUDED = ("femin", "women", "frauen", "femenino", "feminile", "reserve", "u19", "u21", "youth")
FOUND_TTL = 30 * 86400
MISSING_TTL = 3 * 86400


_LOCK = asyncio.Lock()  # une requête à la fois pour tous les calendriers
_PAUSE = [0.0]  # fin de la pause après un refus de Wikidata


async def _get(hass, **params) -> dict:
    await asyncio.sleep(0.5)
    session = async_get_clientsession(hass)
    async with session.get(API, params={**params, "format": "json"},
                           headers={"User-Agent": USER_AGENT},
                           timeout=aiohttp.ClientTimeout(total=10)) as resp:
        resp.raise_for_status()
        return await resp.json(content_type=None)


def _names(entity: dict) -> list[str]:
    out = [v["value"] for v in (entity.get("labels") or {}).values()]
    for values in (entity.get("aliases") or {}).values():
        out += [v["value"] for v in values]
    return [registry.plain(n) for n in out]


def venue_id(entity: dict) -> str | None:
    """Stade actuel (P115) : sans date de fin, rang préféré d'abord."""
    claims = [c for c in (entity.get("claims") or {}).get("P115", [])
              if c.get("rank") != "deprecated" and "P582" not in (c.get("qualifiers") or {})]
    claims.sort(key=lambda c: c.get("rank") != "preferred")
    for claim in claims:
        value = ((claim.get("mainsnak") or {}).get("datavalue") or {}).get("value") or {}
        if value.get("id"):
            return value["id"]
    return None


def matches(entity: dict, name: str) -> bool:
    """Le club trouvé est-il bien celui cherché ? (évite les homonymes et les sections)"""
    wanted = registry.plain(name)
    found = _names(entity)
    if any(x in n for n in found for x in EXCLUDED):
        return False
    words = set(wanted.split())
    return any(n == wanted or words <= set(n.split()) for n in found) or any(
        registry.canonical(n) == registry.canonical(name) is not None for n in found)


def _label(entity: dict) -> str:
    values = entity.get("labels") or {}
    return (values.get("fr") or values.get("en") or {}).get("value", "")


async def _lookup(hass, name: str) -> str:
    search = await _get(hass, action="query", list="search", srsearch=f"{name} {FILTER}", srlimit="5")
    ids = [hit["title"] for hit in search.get("query", {}).get("search", [])]
    if not ids:
        return ""
    data = await _get(hass, action="wbgetentities", ids="|".join(ids),
                      props="claims|labels|aliases", languages="fr|en")
    for qid in ids:  # ordre de pertinence de la recherche
        entity = data.get("entities", {}).get(qid) or {}
        stadium = venue_id(entity)
        if not stadium or not matches(entity, name):
            continue
        place = (await _get(hass, action="wbgetentities", ids=stadium, props="labels|claims",
                            languages="fr|en")).get("entities", {}).get(stadium, {})
        label = _label(place)
        town = next((((c.get("mainsnak") or {}).get("datavalue") or {}).get("value", {}).get("id")
                     for c in (place.get("claims") or {}).get("P131", [])
                     if c.get("rank") != "deprecated"), None)
        if label and town:  # ville du stade (P131)
            data = await _get(hass, action="wbgetentities", ids=town, props="labels", languages="fr|en")
            city = _label(data.get("entities", {}).get(town, {}))
            if city and registry.plain(city) not in registry.plain(label):
                label = f"{label}, {city}"
        return label[:1].upper() + label[1:]
    return ""


async def stadium(hass, name: str, budget: list[int]) -> str:
    """Stade d'un club, gardé sur disque. « budget » limite les recherches par passage."""
    store = hass.data.setdefault("royal_foot_tv_2_stadium_store",
                                 Store(hass, 1, "royal_foot_tv_2.stadiums_v2"))
    cache = hass.data.get("royal_foot_tv_2_stadiums")
    if cache is None:
        cache = hass.data["royal_foot_tv_2_stadiums"] = dict(await store.async_load() or {})
    key = registry.plain(name)
    hit = cache.get(key)
    if hit and time.time() - hit[0] < (FOUND_TTL if hit[1] else MISSING_TTL):
        return hit[1]
    if budget[0] <= 0 or time.monotonic() < _PAUSE[0]:
        return hit[1] if hit else ""
    budget[0] -= 1
    try:
        async with _LOCK:
            value = await _lookup(hass, name)
    except Exception as err:  # noqa: BLE001
        _PAUSE[0] = time.monotonic() + 600
        _LOGGER.warning("Wikidata indisponible (%s), nouvel essai dans 10 min : %s", name, err)
        return hit[1] if hit else ""
    cache[key] = [time.time(), value]
    store.async_delay_save(lambda: cache, 10)
    return value
