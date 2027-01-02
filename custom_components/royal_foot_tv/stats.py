"""Buteurs et passeurs calculés depuis les matchs Highlightly, au fil des jours."""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone

from homeassistant.helpers.storage import Store

from . import highlightly as hl
from . import openligadb

_LOGGER = logging.getLogger(__name__)
DAILY_BUDGET = 30   # requêtes de rattrapage par jour, toutes compétitions réunies
KEEP = 40           # on laisse au moins ce quota au direct et aux détails
# 0 = en premier ; une compétition attend que les rangs précédents soient à jour
TIER = {"uefa_el": 0, "coupe_de_france": 0, "uefa_conf": 1, "jupiler_pro": 2, "ligue2": 3}
PER_RUN = 15
RETRIES = 5  # match sans détail : redemandé une fois par jour, 5 fois au plus
# Début des matchs comptés : phase de ligue européenne, entrée des clubs de Ligue 1 en Coupe
START = {"uefa_el": "09-10", "uefa_conf": "09-10", "coupe_de_france": "12-15"}


def count(match: dict, events: list[dict]) -> list[list]:
    """[joueur, équipe, buts, passes] d'un match (sans les buts contre son camp)."""
    shootout = (match.get("state") or {}).get("description") == "Finished after penalties"
    rows: dict[tuple, list] = {}

    def add(name, team, index):
        if name:
            row = rows.setdefault((hl.player_key(name), team), [name, team, 0, 0])
            row[index] += 1

    for e in events:
        kind = hl.plain(e.get("type"))
        if kind not in ("goal", "penalty"):
            continue
        minute = str(e.get("time") or "")
        if shootout and kind == "penalty" and minute.split("+")[0] in ("120", "121"):
            continue  # séance de tirs au but
        team = (e.get("team") or {}).get("name") or "?"
        add(e.get("player"), team, 2)
        add(e.get("assist"), team, 3)
    return list(rows.values())


class Collector:
    def __init__(self, hass, api: hl.Client, key_id: str) -> None:
        self.hass = hass
        self.api = api
        self._open: dict[str, list] = {}
        self._store = Store(hass, 1, f"royal_foot_tv.stats_{key_id}")
        self._data: dict | None = None
        self._lock = asyncio.Lock()

    async def update(self, league_id: str, season: int) -> None:
        async with self._lock:
            if self._data is None:
                self._data = await self._store.async_load() or {"day": "", "used": 0, "leagues": {}}
            data = self._data
            today = str(datetime.now(timezone.utc).date())
            if data["day"] != today:
                data["day"], data["used"] = today, 0
            league = data["leagues"].get(league_id)
            if not league or league["season"] != season:
                league = data["leagues"][league_id] = {"season": season, "total": 0, "matches": {}}
            try:  # source libre : remplit les buteurs sans toucher au quota
                self._open[league_id] = await openligadb.matches(
                    self.hass, league_id, season, f"{season}-{START.get(league_id, '07-01')}")
            except Exception as err:  # noqa: BLE001
                _LOGGER.debug("OpenLigaDB %s : %s", league_id, err)
            played = [m for m in await self.api.season(league_id, season)
                      if m["state"]["description"] in hl.DONE
                      and m.get("date", "").strip('"') >= f"{season}-{START.get(league_id, '07-01')}"]
            ids = {str(m["id"]) for m in played}
            league["matches"] = {k: v for k, v in league["matches"].items() if k in ids}
            league["total"] = len(played)
            league["games"] = {
                str(m["id"]): [m.get("date", "").strip('"')[:16], (m.get("homeTeam") or {}).get("name", ""),
                               (m.get("awayTeam") or {}).get("name", ""), hl.score_of(m)[0]]
                for m in played}
            todo = [m for m in played if str(m["id"]) not in league["matches"]]
            todo.sort(key=lambda m: m.get("date", ""), reverse=True)  # les plus récents d'abord
            # ensuite, les matchs reçus sans détail : Highlightly a pu les compléter depuis
            retry = league.setdefault("retry", {})  # id -> [dernier jour d'essai, essais]
            for mid in [k for k in retry if k not in ids]:
                del retry[mid]
            todo += [m for m in played
                     if str(m["id"]) in league["matches"] and league["matches"][str(m["id"])] is None
                     and retry.get(str(m["id"]), ["", 0])[0] != today
                     and retry.get(str(m["id"]), ["", 0])[1] < RETRIES]
            waiting = any(
                TIER.get(other, 9) < TIER.get(league_id, 9) and state.get("pending")
                for other, state in data["leagues"].items())
            try:
                # pas de rattrapage juste après un redémarrage
                for m in [] if waiting or self.api.starting else todo[:PER_RUN]:
                    left = self.api.remaining
                    if data["used"] >= DAILY_BUDGET or (left is not None and left <= KEEP):
                        break
                    goals, _ = hl.score_of(m)
                    if goals == [0, 0]:  # aucun but : rien à lire
                        league["matches"][str(m["id"])] = []
                        continue
                    data["used"] += 1
                    mid = str(m["id"])
                    if mid in league["matches"]:  # nouvel essai d'un match sans détail
                        retry[mid] = [today, retry.get(mid, ["", 0])[1] + 1]
                    detail = await self.api.get(f"/matches/{m['id']}", 0, keep=False)
                    detail = detail[0] if isinstance(detail, list) else detail
                    rows = count(detail, detail.get("events") or [])
                    league["matches"][str(m["id"])] = rows or None  # None : sans détail
                    if not rows:
                        _LOGGER.warning(
                            "Buteurs %s : match sans détail : %s - %s (%s, id %s)", league_id,
                            (m.get("homeTeam") or {}).get("name"), (m.get("awayTeam") or {}).get("name"),
                            str(m.get("date", ""))[:10], m["id"])
            finally:  # ce qui a été lu est gardé, même si une requête échoue ensuite
                await self._store.async_save(data)
            league["pending"] = sum(1 for m in played if str(m["id"]) not in league["matches"])
            await self._store.async_save(data)

    def totals(self, league_id: str) -> tuple[list[dict], str]:
        league = (self._data or {}).get("leagues", {}).get(league_id)
        if not league:
            return [], ""
        from .sources import club  # import tardif : sources importe ce module

        players: dict[tuple, dict] = {}

        def add(name, team, goals, assists):
            team = club(team)["displayName"]
            p = players.setdefault((hl.player_key(name), team),
                                   {"name": name, "team": team, "goals": 0, "assists": 0})
            p["goals"] += goals
            p["assists"] += assists

        games = league.get("games", {})
        covered = set()
        # 1. matchs déjà lus chez Highlightly : buts et passes
        for mid, rows in league["matches"].items():
            if rows is not None:
                covered.add(mid)
                for name, team, goals, assists in rows:
                    add(name, team, goals, assists)
        read = len(covered)
        # 2. les autres matchs : buteurs d'OpenLigaDB (chaque match n'est compté qu'une fois)
        for other in self._open.get(league_id, []):
            same = [mid for mid, g in games.items()
                    if g[0] == other["date"][:16] and g[3] == other["score"]]
            if len(same) > 1:
                same = [mid for mid in same if hl.same_team(games[mid][1], other["teams"][0])
                        or hl.same_team(games[mid][2], other["teams"][1])]
            if len(same) != 1 or same[0] in covered:
                continue
            if other["score"] != [0, 0] and not other["goals"]:
                continue  # buteurs non renseignés
            covered.add(same[0])
            for side, name in other["goals"]:
                add(name, games[same[0]][1 + side], 1, 0)
        total = league["total"]
        missing = sum(1 for r in league["matches"].values() if r is None)
        note = f"Buteurs : {len(covered)} matchs sur {total} · Passeurs : {read} sur {total}"
        if league_id in START:
            note = f"Phase principale. {note}"
        if len(covered) > read:
            note += " (buteurs en partie via OpenLigaDB)"
        elif missing:
            note += f" ({missing} sans détail)"
        return list(players.values()), note
