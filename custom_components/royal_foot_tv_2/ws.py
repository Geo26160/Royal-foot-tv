"""Commande websocket (détail d'un match) et action de diagnostic."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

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


async def _estimate(hass: HomeAssistant, league_id: str, home: str, away: str) -> dict | None:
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
    return estimate(leagues, league_id, club(home)["id"], club(away)["id"])


def _fallback(proba: dict) -> dict:
    """Réponse minimale quand Highlightly n'a rien à fournir."""
    return {"header": {"competitions": [{"competitors": [], "status": {"type": {"state": "pre"}}}]},
            "keyEvents": [], "boxscore": {"teams": []}, "rosters": [], "probabilities": proba}


@websocket_api.websocket_command({
    vol.Required("type"): "royal_foot_tv_2/match",
    vol.Required("league"): str, vol.Required("home"): str, vol.Required("away"): str,
    vol.Required("kickoff"): str, vol.Required("need"): vol.In(["live", "summary", "lineups"]),
})
@websocket_api.async_response
async def ws_match(hass, connection, msg) -> None:
    key = _key(hass)
    league_id = next((k for k, v in LEAGUES.items() if v["code"].lower() == msg["league"].lower()), None)
    proba = None
    if league_id and msg["need"] == "summary":
        proba = await _estimate(hass, league_id, msg["home"], msg["away"])
        kickoff = datetime.fromisoformat(msg["kickoff"])
        # Highlightly n'a rien à plus de 7 jours : inutile de dépenser une requête
        if proba and kickoff - datetime.now(timezone.utc) > timedelta(days=7):
            connection.send_result(msg["id"], _fallback(proba))
            return
    if not key or league_id not in hl.NAMES:
        if proba:
            connection.send_result(msg["id"], _fallback(proba))
            return
        connection.send_error(msg["id"], "no_key", "Clé Highlightly manquante")
        return
    try:
        api = hl.client(hass, key)
        kickoff = datetime.fromisoformat(msg["kickoff"])
        near = -timedelta(hours=3) < datetime.now(timezone.utc) - kickoff < timedelta(hours=3)
        if near:
            found = await api.live(league_id, kickoff, msg["home"], msg["away"])
        else:
            found = await api.find(league_id, kickoff, msg["home"], msg["away"], False)
        if not found:
            if proba:
                connection.send_result(msg["id"], _fallback(proba))
                return
            connection.send_error(msg["id"], "not_found", "Match introuvable chez Highlightly")
            return
        lineups = None
        if msg["need"] != "live":  # le direct tient dans la liste du jour (1 requête)
            desc = found["state"]["description"]
            ttl = 86400 if desc in hl.DONE else hl.LIVE_TTL if desc in hl.LIVE else 1800
            detail = await api.get(f"/matches/{found['id']}", ttl)
            found = detail[0] if isinstance(detail, list) else detail
        if msg["need"] == "lineups":
            lineups = await api.get(f"/lineups/{found['id']}", 900 if near else 86400)
        result = hl.summary(found, lineups)
        real = result["probabilities"]
        # En coupe, on écarte une prévision qui donne favori le club de division inférieure
        upset = bool(league_id == "coupe_de_france" and real and proba
                     and (real["home"] - real["away"]) * (proba["home"] - proba["away"]) < 0
                     and abs(proba["home"] - proba["away"]) > 20)
        if (not real or upset) and result["live"]["state"] == "pre":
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
            hass, "\n".join(lines), "Royal Foot TV 2 : diagnostic", f"{DOMAIN}_diagnostic")

    hass.services.async_register(DOMAIN, "diagnostic", diagnostic)
