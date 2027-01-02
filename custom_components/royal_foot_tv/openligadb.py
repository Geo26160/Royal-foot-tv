"""Buteurs depuis OpenLigaDB (base libre, licence ODbL, sans clé). Pas de passeurs."""
from __future__ import annotations

import time
from datetime import datetime

import aiohttp

from homeassistant.helpers.aiohttp_client import async_get_clientsession

URL = "https://api.openligadb.de/getmatchdata/{shortcut}/{season}"
LEAGUES = {"bundesliga2": "bl2", "liga3": "bl3"}  # calendrier, scores et buteurs
SHORTCUTS = {"uefa_el": "uel{season}", "uefa_conf": "uecl{season}"}
_CACHE: dict[str, tuple[float, list]] = {}


def parse(data: list, start: str) -> list[dict]:
    """Matchs terminés avec leurs buteurs : côté 0 = domicile, 1 = extérieur."""
    out = []
    for m in data or []:
        date = str(m.get("matchDateTimeUTC") or "")
        if not m.get("matchIsFinished") or date < start:
            continue
        goals, previous = [], [0, 0]
        for g in sorted(m.get("goals") or [], key=lambda g: (g.get("scoreTeam1") or 0) + (g.get("scoreTeam2") or 0)):
            score = [g.get("scoreTeam1") or 0, g.get("scoreTeam2") or 0]
            side = 0 if score[0] > previous[0] else 1
            previous = score
            name = (g.get("goalGetterName") or "").strip()
            if name and not g.get("isOwnGoal"):
                goals.append((side, name))
        out.append({"date": date, "goals": goals, "score": previous,
                    "teams": [m["team1"]["teamName"], m["team2"]["teamName"]]})
    return out


async def matches(hass, league_id: str, season: int, start: str) -> list[dict]:
    if league_id not in SHORTCUTS:
        return []
    url = URL.format(shortcut=SHORTCUTS[league_id].format(season=season), season=season)
    hit = _CACHE.get(url)
    if not hit or time.monotonic() - hit[0] > 3 * 3600:
        session = async_get_clientsession(hass)
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=20)) as resp:
            resp.raise_for_status()
            hit = _CACHE[url] = (time.monotonic(), await resp.json(content_type=None))
    return parse(hit[1], start)


async def season_matches(hass, league_id: str, season: int) -> list[dict]:
    """Saison complète d'un championnat (réponse brute), gardée 10 minutes."""
    url = URL.format(shortcut=LEAGUES[league_id], season=season)
    hit = _CACHE.get(url)
    if not hit or time.monotonic() - hit[0] > 600:
        session = async_get_clientsession(hass)
        try:
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=20)) as resp:
                resp.raise_for_status()
                hit = _CACHE[url] = (time.monotonic(), await resp.json(content_type=None))
        except (aiohttp.ClientError, TimeoutError, ValueError):
            if not hit:
                raise
    return hit[1] or []


def final_score(match: dict) -> list[int] | None:
    """Score final d'un match terminé, sinon None."""
    if not match.get("matchIsFinished"):
        return None
    for r in match.get("matchResults") or []:
        if r.get("resultTypeID") == 2:
            return [r.get("pointsTeam1"), r.get("pointsTeam2")]
    return None


def scorers(data: list) -> list[dict]:
    """Classement des buteurs (hors buts contre son camp)."""
    players: dict[tuple[str, str], int] = {}
    for m in data:
        previous = 0
        for g in sorted(m.get("goals") or [],
                        key=lambda g: (g.get("scoreTeam1") or 0) + (g.get("scoreTeam2") or 0)):
            first = g.get("scoreTeam1") or 0
            team = m["team1" if first > previous else "team2"]["teamName"]
            previous = first
            name = (g.get("goalGetterName") or "").strip()
            if name and not g.get("isOwnGoal"):
                players[(name, team)] = players.get((name, team), 0) + 1
    return [{"name": n, "team": t, "goals": c, "assists": 0} for (n, t), c in players.items()]
