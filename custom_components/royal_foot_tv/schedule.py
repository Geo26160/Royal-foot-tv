"""Coupe de France : complète automatiquement l'horaire et le stade des matchs à venir.

Heure : correction manuelle > Wikipédia > footao > TheSportsDB > source principale.
Lieu : correction manuelle > Wikipédia > fiche Highlightly > TheSportsDB > stade habituel
(registre, puis Wikidata).
Ce qui a été trouvé est gardé sur disque : une page qui change ne l'efface plus.
"""
from __future__ import annotations

import logging
import time
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import aiohttp

from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store

from . import registry, wikidata, wikipedia
from .const import DOMAIN, FOOTAO_DATA_KEY

_LOGGER = logging.getLogger(__name__)
TSDB = "https://www.thesportsdb.com/api/v1/json/123/searchevents.php"
PARIS = ZoneInfo("Europe/Paris")
_CACHE: dict[str, tuple[float, dict | None]] = {}
MAX_MATCHES = 48  # un tour complet des 32es compte 32 matchs
HL_RESERVE = 15  # requêtes Highlightly laissées au direct
TSDB_PER_RUN = 20  # la clé gratuite limite le nombre d'appels par minute


def is_placeholder(date: datetime) -> bool:
    """Minuit (heure de Paris) : la source connaît le jour, pas l'heure."""
    local = date.astimezone(PARIS)
    return local.hour == 0 and local.minute == 0


def _when(event: dict) -> datetime:
    return datetime.fromisoformat(event["date"].replace("Z", "+00:00"))


def _stamp(event: dict, date: datetime) -> None:
    event["date"] = date.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")


def _teams(event: dict) -> list[str]:
    return [c["team"]["displayName"] for c in event["competitions"][0]["competitors"]]


def from_footao(matches: list[dict], near: datetime) -> datetime | None:
    """Heure du match de Coupe de France listé sur la page footao du club.

    La page est celle du club et il ne joue qu'un match par tour : la compétition et la
    date suffisent, sans dépendre de la façon dont footao écrit les noms.
    """
    found = []
    for m in matches:
        if "coupe de france" not in (m.get("competition_label") or "").lower():
            continue
        try:
            date = datetime.strptime(m["datetime"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=PARIS)
        except (KeyError, ValueError):
            continue
        if abs(date - near) <= timedelta(days=3):
            found.append((bool(m.get("kept")), abs(date - near), date))
    # une entrée encore présente sur la page l'emporte sur une ancienne gardée en cache
    fresh = [f for f in found if not f[0]] or found
    return min(fresh, key=lambda f: f[1])[2] if fresh else None


def from_tsdb(data: dict, near: datetime) -> tuple[datetime | None, str]:
    """(heure fiable ou None, stade) d'une réponse TheSportsDB."""
    for e in data.get("event") or []:
        stamp = e.get("strTimestamp") or f"{e.get('dateEvent')}T{e.get('strTime') or '00:00:00'}"
        try:
            date = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        except ValueError:
            continue
        date = date if date.tzinfo else date.replace(tzinfo=timezone.utc)
        if abs(date - near) > timedelta(days=3):
            continue
        # 00 h, 12 h, 13 h ou 14 h pile : horaires provisoires fréquents, on ne les impose pas
        reliable = not (date.astimezone(timezone.utc).hour in (0, 12, 13) and date.minute == 0)
        return (date if reliable else None), (e.get("strVenue") or "")
    return None, ""


async def _tsdb(hass, home: str, away: str, season: int, budget: list[int]) -> dict:
    name = f"{home}_vs_{away}".replace(" ", "_")
    hit = _CACHE.get(name)
    if hit and time.monotonic() - hit[0] < 6 * 3600:
        return hit[1] or {}
    if budget[0] <= 0:
        return {}
    budget[0] -= 1
    data, stamp = None, time.monotonic()
    try:
        session = async_get_clientsession(hass)
        async with session.get(TSDB, params={"e": name, "s": f"{season}-{season + 1}"},
                               timeout=aiohttp.ClientTimeout(total=10)) as resp:
            resp.raise_for_status()
            data = await resp.json(content_type=None)
    except Exception as err:  # noqa: BLE001
        _LOGGER.debug("TheSportsDB %s : %s", name, err)
        stamp -= 6 * 3600 - 900  # erreur : nouvel essai dans 15 min, pas dans 6 h
    _CACHE[name] = (stamp, data)
    return data or {}


async def _hl_venue(client, event: dict) -> str:
    """Lieu d'après la fiche Highlightly du match (1 requête par match et par jour)."""
    match_id = event.get("hl_id")
    if not client or not match_id or (client.remaining is not None and client.remaining <= HL_RESERVE):
        return ""
    if await client.venue_unknown(match_id):
        return ""
    try:
        detail = await client.get(f"/matches/{match_id}", 86400)
        detail = detail[0] if isinstance(detail, list) else detail
        venue = (detail or {}).get("venue") or {}
        name, city = venue.get("name") or "", venue.get("city") or ""
        if not name:
            client.remember(f"_novenue|{match_id}", True)
        return f"{name} ({city})" if name and city and city not in name else name
    except Exception as err:  # noqa: BLE001
        _LOGGER.debug("Lieu Highlightly indisponible : %s", err)
        client.remember(f"_novenue|{match_id}", True)
        return ""


async def _facts(hass) -> tuple[Store, dict]:
    store = hass.data.setdefault("royal_foot_tv_facts_store",
                                 Store(hass, 1, "royal_foot_tv.match_facts"))
    data = hass.data.get("royal_foot_tv_facts")
    if data is None:
        data = hass.data["royal_foot_tv_facts"] = dict(await store.async_load() or {})
    return store, data


def _key(event: dict) -> str:
    home, away = (c["team"]["id"] for c in event["competitions"][0]["competitors"])
    return f"{home}|{away}|{event['season']['year']}"


async def apply(hass, league_id: str, events: list[dict], hl_client=None) -> None:
    if league_id != "coupe_de_france":
        return
    now = datetime.now(timezone.utc)
    upcoming = sorted(
        (e for e in events if not e["status"]["type"]["completed"]
         and now - timedelta(days=1) < _when(e) < now + timedelta(days=30)),
        key=_when)[:MAX_MATCHES]
    client = hass.data.get(FOOTAO_DATA_KEY)
    footao = client is not None and any(
        e.data.get("footao", True) for e in hass.config_entries.async_entries(DOMAIN))
    if footao and upcoming:
        try:
            # un club connu par match suffit pour obtenir la date et l'heure
            wanted = [next((n for n in _teams(e) if client.knows(n)), None) for e in upcoming]
            await client.async_refresh_many([client.eq_for_team("", n) for n in wanted if n])
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("footao (horaires) : %s", err)

    store, facts = await _facts(hass)
    changed = False
    budget = [TSDB_PER_RUN]
    pages: dict[int, str] = {}
    for event in upcoming:
        home, away = _teams(event)
        near = _when(event)
        known = facts.get(_key(event), {})
        if wikipedia.is_vague(known.get("venue", "")):  # « Stade » enregistré par la 0.6.5
            known = {k: v for k, v in known.items() if k not in ("venue", "source")}
            facts[_key(event)], changed = known, True
        date, tsdb_venue = from_tsdb(
            await _tsdb(hass, home, away, event["season"]["year"], budget), near)
        if footao:
            for name in (away, home):
                found = from_footao(client.matches_for(client.eq_for_team("", name)), near) if client.knows(name) else None
                if found:
                    date = found
                    break
        season = event["season"]["year"]
        if season not in pages:
            pages[season] = await wikipedia.season_text(hass, season)
        wiki_date, venue = wikipedia.find(pages[season], home, away)
        if wiki_date and abs(wiki_date - near) <= timedelta(days=3):
            date = wiki_date
        source = "wikipedia" if venue else ""
        if not venue and not known.get("venue"):  # la fiche coûte du quota : seulement si besoin
            venue = await _hl_venue(hl_client, event)
            source = "highlightly" if venue else ""
        if not venue and not known.get("venue") and tsdb_venue:
            venue, source = tsdb_venue, "thesportsdb"
        new = dict(known)
        if date:
            new["date"] = date.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
        if venue:
            new["venue"], new["source"] = venue, source
        if new != known:
            facts[_key(event)] = new
            changed = True

    # matchs déjà joués : le lieu est sur la même page (aucune requête de plus)
    for event in events:
        key = _key(event)
        if facts.get(key, {}).get("source") == "wikipedia":
            continue
        season = event["season"]["year"]
        if season not in pages:
            pages[season] = await wikipedia.season_text(hass, season)
        venue = wikipedia.find(pages[season], *_teams(event))[1]
        if venue:
            facts[key] = {**facts.get(key, {}), "venue": venue, "source": "wikipedia"}
            changed = True

    lookups = [6]
    shown = {_key(e) for e in upcoming}
    for event in events:
        known = facts.get(_key(event), {})
        # une heure gardée ne sert que si elle reste proche de la date actuelle (match reporté)
        if known.get("date"):
            saved = datetime.fromisoformat(known["date"].replace("Z", "+00:00"))
            if abs(saved - _when(event)) <= timedelta(days=3):
                _stamp(event, saved)
        venue, usual, source = known.get("venue"), False, known.get("source", "")
        if venue and wikipedia.is_vague(venue):
            venue = None
        if venue:
            venue = registry.with_city(venue, _teams(event)[0])
        if not venue:
            home = _teams(event)[0]
            venue, source = registry.stadium(home), "registre"
            if not venue and _key(event) in shown:
                venue, source = await wikidata.stadium(hass, home, lookups), "wikidata"
            usual = bool(venue)
        if venue:
            event["competitions"][0]["venue"] = {"fullName": venue, "usual": usual, "source": source}
    if changed:
        store.async_delay_save(lambda: facts, 10)
