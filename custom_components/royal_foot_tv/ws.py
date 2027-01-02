"""Commande websocket (détail d'un match) et action de diagnostic."""
from __future__ import annotations

import logging
import time
import asyncio
from datetime import datetime, timedelta, timezone

import aiohttp
import voluptuous as vol

from homeassistant.components import persistent_notification, websocket_api
from homeassistant.core import HomeAssistant, callback

from . import highlightly as hl
from .const import DOMAIN, LEAGUES
from .estimate import DOMESTIC, EUROPE, estimate
from .sources import PublicSource, club

_LOGGER = logging.getLogger(__name__)


def _key(hass: HomeAssistant) -> str:
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.data.get("highlightly_key"):
            return entry.data["highlightly_key"]
    return ""


async def _estimate(hass: HomeAssistant, league_id: str, home: str, away: str,
                    kickoff: datetime) -> dict | None:
    """Estimation locale ; les saisons viennent du cache des sources."""
    leagues = {}
    for coordinator in hass.data.get(DOMAIN, {}).values():
        source = getattr(coordinator, "source", None)
        if getattr(source, "last_events", None):
            events = source.last_events
            if source.league_id in EUROPE:  # hors tours de qualification
                events = [e for e in events if e["date"][5:10] >= "09-10" or e["date"][5:7] < "07"]
            leagues[source.league_id] = events
    if league_id in EUROPE:
        # championnats des deux clubs, s'ils ne sont pas déjà ajoutés (sans Highlightly)
        api_key = next((e.data["api_key"] for e in hass.config_entries.async_entries(DOMAIN)
                        if e.data.get("api_key")), "")
        teams = {club(home)["id"], club(away)["id"]}
        known = lambda: {c["team"]["id"] for k in DOMESTIC for e in leagues.get(k, [])
                         for c in e["competitions"][0]["competitors"]}
        for key in DOMESTIC:
            if teams <= known():
                break
            if key in leagues or key in ("ligue2", "jupiler_pro"):
                continue
            try:
                leagues[key] = await PublicSource(hass, key, api_key).events()
            except Exception as err:  # noqa: BLE001
                _LOGGER.debug("Championnat %s indisponible : %s", key, err)
    # résultats connus avant le coup d'envoi seulement : l'estimation ne change
    # ni pendant le match ni après
    leagues = {k: [e for e in events if not e["status"]["type"]["completed"]
                   or datetime.fromisoformat(e["date"].replace("Z", "+00:00")) < kickoff]
               for k, events in leagues.items()}
    return estimate(leagues, league_id, club(home)["id"], club(away)["id"])


def _fallback(proba: dict) -> dict:
    """Réponse minimale quand Highlightly n'a rien à fournir."""
    return {"header": {"competitions": [{"competitors": [], "status": {"type": {"state": "pre"}}}]},
            "keyEvents": [], "boxscore": {"teams": []}, "rosters": [], "probabilities": proba}


@websocket_api.websocket_command({
    vol.Required("type"): "royal_foot_tv/match",
    vol.Required("league"): str, vol.Required("home"): str, vol.Required("away"): str,
    vol.Required("kickoff"): str, vol.Required("need"): vol.In(["live", "summary", "lineups"]),
    vol.Optional("popup"): bool,
})
@websocket_api.async_response
async def ws_match(hass, connection, msg) -> None:
    key = _key(hass)
    league_id = next((k for k, v in LEAGUES.items() if v["code"].lower() == msg["league"].lower()), None)
    proba = None
    if league_id and msg["need"] == "summary":
        proba = await _estimate(hass, league_id, msg["home"], msg["away"],
                                datetime.fromisoformat(msg["kickoff"]))
    if not key or league_id not in hl.NAMES:
        if proba:
            connection.send_result(msg["id"], _fallback(proba))
            return
        connection.send_error(msg["id"], "no_key", "Clé Highlightly manquante")
        return
    try:
        api = hl.client(hass, key)
        kickoff = datetime.fromisoformat(msg["kickoff"])
        need = msg["need"]
        since = datetime.now(timezone.utc) - kickoff
        # Match à venir : rien à demander (sauf les compositions, gérées à part)
        if since < -timedelta(minutes=1) and need != "lineups":
            connection.send_result(msg["id"], _fallback(proba))
            return
        if need == "lineups" and since < -timedelta(minutes=30):
            connection.send_result(msg["id"], _fallback(proba))
            return
        record = f"fiche|{league_id}|{kickoff.astimezone(timezone.utc).date()}|{hl.plain(msg['home'])}|{hl.plain(msg['away'])}"
        saved = await api.archived(record)
        # fiche d'un match terminé, relevée 4 h après le coup d'envoi : définitive
        final = bool(saved) and saved[0] >= (kickoff + timedelta(hours=4)).timestamp()
        found = saved[1] if saved and (final or (time.time() - saved[0] < 1800 and since > timedelta(hours=3))) else None
        if not found:
            if timedelta(0) <= since < timedelta(hours=3):
                found = await api.live(league_id, kickoff, msg["home"], msg["away"])
            else:
                found = await api.find(league_id, kickoff, msg["home"], msg["away"], False)
            if not found:
                if proba:
                    connection.send_result(msg["id"], _fallback(proba))
                    return
                connection.send_error(msg["id"], "not_found", "Match introuvable chez Highlightly")
                return
            # le direct et les compositions d'avant-match tiennent dans la liste du jour
            if need != "live" and since >= timedelta(0):
                try:
                    found = await api.match_detail(found, need == "lineups" or msg.get("popup", False))
                    if found["state"]["description"] in hl.DONE:
                        keep = ("id", "homeTeam", "awayTeam", "state", "events", "statistics")
                        await api.archive(record, {k: found.get(k) for k in keep})
                except (aiohttp.ClientError, asyncio.TimeoutError, ValueError):
                    if need != "lineups":  # les compositions restent affichables
                        raise
        # la liste du jour vient peut-être d'être reçue : les capteurs affichent ses scores
        if timedelta(0) <= since < timedelta(hours=4):
            for coordinator in hass.data.get(DOMAIN, {}).values():
                if coordinator.source.league_id == league_id:
                    hass.async_create_task(coordinator.async_request_refresh())
        lineups = await api.lineups(found["id"], kickoff) if need == "lineups" else None
        result = hl.summary(found, lineups)
        # Probabilités : uniquement notre estimation locale
        result["probabilities"] = proba
        connection.send_result(msg["id"], result)
    except Exception as err:  # noqa: BLE001
        _LOGGER.warning("Highlightly : %s", err)
        if proba:
            connection.send_result(msg["id"], _fallback(proba))
            return
        connection.send_error(msg["id"], "error", str(err))


@callback
def async_register(hass: HomeAssistant) -> None:
    if hass.data.get(f"{DOMAIN}_ws"):
        return
    hass.data[f"{DOMAIN}_ws"] = True
    websocket_api.async_register_command(hass, ws_match)

    async def diagnostic(call) -> None:
        key, lines = _key(hass), []
        if not key:
            lines.append("Aucune clé Highlightly configurée.")
        else:
            api = hl.client(hass, key)
            today = datetime.now(timezone.utc).date()
            season = today.year if today.month >= 7 else today.year - 1
            for league_id in hl.NAMES:
                name = LEAGUES[league_id]["name"]
                try:
                    league = await api.league(league_id)
                    data = await api.get("/matches", 24 * 3600, {
                        "leagueId": str(league["id"]), "season": str(season), "limit": "100", "offset": "0"})
                    total = (data.get("pagination") or {}).get("totalCount", len(data.get("data", [])))
                    lines.append(f"- **{name}** : OK, {total} matchs en {season}")
                except Exception as err:  # noqa: BLE001
                    lines.append(f"- **{name}** : {err}")
            lines.append(f"\nRequêtes restantes aujourd'hui : {api.remaining}")
        persistent_notification.async_create(
            hass, "\n".join(lines), "Royal Foot TV : diagnostic", f"{DOMAIN}_diagnostic")

    hass.services.async_register(DOMAIN, "diagnostic", diagnostic)
