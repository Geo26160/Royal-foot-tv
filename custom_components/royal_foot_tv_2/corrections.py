"""Corrections manuelles d'horaire et de stade (quand la source n'est pas à jour)."""
from __future__ import annotations

from datetime import datetime, timezone

from homeassistant.helpers.storage import Store


def _store(hass) -> Store:
    return hass.data.setdefault("royal_foot_tv_2_corrections_store",
                                Store(hass, 1, "royal_foot_tv_2.corrections"))


async def load(hass) -> dict:
    data = hass.data.get("royal_foot_tv_2_corrections")
    if data is None:
        data = hass.data["royal_foot_tv_2_corrections"] = dict(await _store(hass).async_load() or {})
    return data


def key_of(league_id: str, event: dict) -> str:
    home, away = (c["team"]["id"] for c in event["competitions"][0]["competitors"])
    return f"{league_id}|{home}|{away}|{event['season']['year']}"


async def save(hass, key: str, date: datetime | None, venue: str, remove: bool) -> None:
    data = await load(hass)
    if remove:
        data.pop(key, None)
    else:
        item = dict(data.get(key, {}))
        if date:
            item["date"] = date.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
        if venue:
            item["venue"] = venue
        data[key] = item
    await _store(hass).async_save(data)


async def apply(hass, league_id: str, events: list[dict]) -> None:
    data = await load(hass)
    for event in events:
        item = data.get(key_of(league_id, event))
        if not item:
            continue
        if item.get("date"):
            event["date"] = item["date"]
        if item.get("venue"):
            event["competitions"][0]["venue"] = {"fullName": item["venue"]}
