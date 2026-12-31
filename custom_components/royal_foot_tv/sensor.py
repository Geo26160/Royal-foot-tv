"""Capteurs pour l'intégration Royal Foot TV (sources publiques + chaînes TV footao)."""
from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import logos
from .const import CONF_TEAM_NAME, DOMAIN, LEAGUES, device_name
from .teams import display_name
from .coordinator import RoyalFootCoordinator, result_for, team_logo


def compact(m: dict, tv_info: dict[str, Any] | None = None) -> dict:
    """Version légère d'un match, enrichie avec les diffuseurs TV Footao."""
    tv_info = tv_info or {}
    return {
        "home": m["home"]["name"],
        "away": m["away"]["name"],
        "id": m["id"],
        "home_id": m["home"]["id"],
        "away_id": m["away"]["id"],
        "home_logo": m["home"]["logo"],
        "away_logo": m["away"]["logo"],
        "home_level": m["home"].get("level"),
        "away_level": m["away"].get("level"),
        "home_score": m["home"]["score"],
        "away_score": m["away"]["score"],
        "home_pens": (m.get("shootout") or {}).get("home"),
        "away_pens": (m.get("shootout") or {}).get("away"),
        "kickoff": m["kickoff"].isoformat(),
        "state": m["state"],
        "clock": m.get("clock"),
        "live_paused": m.get("live_paused", False),
        "live_data_at": m.get("live_data_at"),
        "venue": m["venue"],
        "venue_usual": m.get("venue_usual", False),
        "venue_source": m.get("venue_source", ""),
        "time_confirmed": m.get("time_confirmed", True),
        **({"home_form": m["home"]["form"], "away_form": m["away"]["form"]} if "form" in m["home"] else {}),
        "diffuseurs": tv_info.get("diffuseurs", []),
        "diffuseurs_texte": tv_info.get("diffuseurs_texte", ""),
        "diffuseur1": tv_info.get("diffuseur1", ""),
        "diffuseur2": tv_info.get("diffuseur2", ""),
        "logo1": tv_info.get("logo1", ""),
        "logo2": tv_info.get("logo2", ""),
    }


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Crée les capteurs pour cette entrée."""
    coordinator: RoyalFootCoordinator = hass.data[DOMAIN][entry.entry_id]
    # Sans équipe favorite, les capteurs prennent le nom de la compétition
    league_name = LEAGUES.get(entry.data.get("league", ""), {}).get("name", "")
    team_name = entry.data[CONF_TEAM_NAME] or league_name

    api = getattr(coordinator.source, "hl", None)
    owner = hass.data.setdefault(f"{DOMAIN}_quota", entry.entry_id) if api else None
    if owner == entry.entry_id:
        async_add_entities([RoyalFootQuotaSensor(api)])

    async_add_entities(
        [
            RoyalFootNextMatchSensor(coordinator, entry, team_name),
            RoyalFootTvBroadcastSensor(coordinator, entry, team_name),
            RoyalFootLastResultSensor(coordinator, entry, team_name),
            RoyalFootStandingsSensor(coordinator, entry, team_name),
            RoyalFootMatchdaySensor(coordinator, entry, team_name),
            RoyalFootFormSensor(coordinator, entry, team_name),
            RoyalFootSyncStatusSensor(coordinator, entry, team_name),
            *([RoyalFootLeadersSensor(coordinator, entry, team_name)] if coordinator.source.has_leaders else []),
            RoyalFootSelectionNextMatchSensor(coordinator, entry, team_name),
            RoyalFootSelectionLastResultSensor(coordinator, entry, team_name),
        ]
    )


class RoyalFootBaseSensor(CoordinatorEntity[RoyalFootCoordinator], SensorEntity):
    """Capteur de base avec device info commun."""

    @property
    def attribution(self) -> str:
        return getattr(self.coordinator.source, "attribution", "")

    @property
    def name(self):
        """Sans équipe suivie, évite « Ligue 2 Ligue 2 — … » (l'appareil porte déjà le nom)."""
        full = self._attr_name
        if not self._entry.data.get(CONF_TEAM_NAME) and full and full.startswith(f"{self._league_name} — "):
            return full.split(" — ", 1)[1]
        return full

    def __init__(
        self,
        coordinator: RoyalFootCoordinator,
        entry: ConfigEntry,
        team_name: str,
        unique_suffix: str,
    ) -> None:
        """Initialise le capteur."""
        super().__init__(coordinator)
        self._entry = entry
        self._team_name = team_name
        self._league_name = LEAGUES.get(entry.data.get("league", ""), {}).get("name", "")
        self._attr_unique_id = f"{entry.entry_id}_{unique_suffix}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=device_name(team_name),
            manufacturer="Royal Foot TV",
            model=self._league_name,
        )

    def _flag_selection(self, attrs: dict) -> dict:
        """Sans équipe favorite, ces capteurs décrivent l'équipe sélectionnée, pas une favorite."""
        if not self.coordinator.has_favorite:
            attrs["selection"] = True
        # Toujours exposés : les cartes s'en servent pour relier « journée » et « match »
        attrs.setdefault("league_code", self.coordinator.league_code)
        attrs["knockout"] = LEAGUES.get(self.coordinator.league_id, {}).get("standings", True) is False
        attrs.setdefault("league", self._league_name)
        return attrs

    def _subject(self) -> tuple[str, str]:
        """(identifiant, nom) de l'équipe décrite par ce capteur."""
        return str(self.coordinator.team_id), self.coordinator.team_name

    def _match_attrs(self, match: dict) -> dict:
        """Attributs d'un match vu par l'équipe suivie (format lu par les cartes)."""
        team_id, team_name = self._subject()
        is_home = match["home"]["id"] == team_id
        opponent = match["away"] if is_home else match["home"]
        mine = match["home"] if is_home else match["away"]
        return {
            "team": team_name,
            "team_logo": mine["logo"],
            "league": self._league_name,
            "match_state": match["state"],  # pre / in / post
            "match_clock": match.get("clock"),
            "live_paused": match.get("live_paused", False),
            "live_data_at": match.get("live_data_at"),
            "home_team": match["home"]["name"],
            "away_team": match["away"]["name"],
            "home_logo": match["home"]["logo"],
            "away_logo": match["away"]["logo"],
            "home_level": match["home"].get("level"),
            "away_level": match["away"].get("level"),
            "opponent_level": opponent.get("level"),
            "home_score": match["home"]["score"],
            "away_score": match["away"]["score"],
            "home_pens": (match.get("shootout") or {}).get("home"),
            "away_pens": (match.get("shootout") or {}).get("away"),
            "venue": match["venue"],
            "venue_usual": match.get("venue_usual", False),
            "venue_source": match.get("venue_source", ""),
            "time_confirmed": match.get("time_confirmed", True),
            "at_home": is_home,
            "opponent": opponent["name"],
            "opponent_logo": opponent["logo"],
            "kickoff": match["kickoff"].isoformat(),
        }


class _FormMixin:
    """Forme des équipes d'un match (popup des cartes « Prochain match » / « Dernier résultat »)."""

    def _team_form(self, team_id: str) -> list[dict]:
        """5 derniers résultats d'une équipe, du plus ancien au plus récent."""
        out = []
        for m in self.coordinator.card_last_matches_for(team_id, 5):
            at_home = m["home"]["id"] == str(team_id)
            opp = m["away"] if at_home else m["home"]
            out.append(
                {
                    "result": result_for(m, str(team_id)) or "?",
                    "opponent": opp["name"],
                    "score": m["home" if at_home else "away"]["score"],
                    "opponent_score": opp["score"],
                    "at_home": at_home,
                    "date": m["kickoff"].isoformat(),
                }
            )
        return out


class RoyalFootNextMatchSensor(_FormMixin, RoyalFootBaseSensor):
    """Capteur : prochain match de l'équipe enrichi avec les chaînes TV."""

    _attr_icon = "mdi:soccer"
    _unrecorded_attributes = frozenset(
        {"opponent_logo", "team_logo", "home_logo", "away_logo", "logo1", "logo2",
         "home_form", "away_form"}
    )

    def __init__(self, coordinator, entry, team_name) -> None:
        """Initialise."""
        super().__init__(coordinator, entry, team_name, "next_match")
        self._attr_name = f"{team_name} — Prochain match"

    def _next(self) -> dict | None:
        return self.coordinator.card_next_match()

    @property
    def native_value(self) -> str | None:
        """Retourne la date du prochain match comme état principal."""
        match = self._next()
        return match["kickoff"].isoformat() if match else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return self._flag_selection(self._attrs())

    def _attrs(self) -> dict[str, Any]:
        """Expose les détails du match + les diffuseurs TV."""
        match = self._next()
        if not match:
            return {"team": self._subject()[1]}
        attrs = self._match_attrs(match)
        attrs["home_team_logo"] = match["home"]["logo"]
        attrs["away_team_logo"] = match["away"]["logo"]
        # Forme des deux équipes (popup de la carte « Prochain match »)
        attrs["home_form"] = self._team_form(match["home"]["id"])
        attrs["away_form"] = self._team_form(match["away"]["id"])
        # Identifiants du match (onglet « Compositions » du popup)
        attrs["event_id"] = match["id"]
        attrs["league_code"] = self.coordinator.league_code

        tv = self.coordinator.tv_for_match(match)
        attrs["diffuseurs"] = tv.get("diffuseurs", [])
        attrs["diffuseurs_texte"] = tv.get("diffuseurs_texte", "")
        attrs["diffuseur1"] = tv.get("diffuseur1", "")
        attrs["diffuseur2"] = tv.get("diffuseur2", "")
        attrs["logo1"] = tv.get("logo1", "")
        attrs["logo2"] = tv.get("logo2", "")
        if tv:
            attrs["source_tv"] = "https://www.footao.tv"
        return attrs


class RoyalFootTvBroadcastSensor(RoyalFootBaseSensor):
    """Capteur dédié : chaîne(s) TV diffusant le prochain match de l'équipe."""

    _attr_icon = "mdi:television-classic"
    _unrecorded_attributes = frozenset({"logo1", "logo2"})

    def __init__(self, coordinator, entry, team_name) -> None:
        """Initialise."""
        super().__init__(coordinator, entry, team_name, "tv_broadcast")
        self._attr_name = f"{team_name} — Diffusion TV"

    def _tv(self) -> dict[str, Any]:
        match = self.coordinator.card_next_match()
        return self.coordinator.tv_for_match(match) if match else {}

    @property
    def native_value(self) -> str:
        """Nom de la chaîne (ex: « Ligue 1+ »), « Non diffusé » ou « Inconnu »."""
        tv = self._tv()
        if not tv:
            return "Inconnu"  # Footao ne connaît pas ce match (autre compétition, autre journée…)
        return tv.get("diffuseurs_texte") or "Non diffusé"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return self._flag_selection(self._attrs())

    def _attrs(self) -> dict[str, Any]:
        """Expose le détail des diffuseurs et logos sprites Footao."""
        match = self.coordinator.card_next_match()
        tv = self._tv()
        return {
            "team": self._subject()[1],
            "source_tv": "https://www.footao.tv",
            "kickoff": match["kickoff"].isoformat() if match else "",
            "diffuseurs": tv.get("diffuseurs", []),
            "diffuseur1": tv.get("diffuseur1", ""),
            "diffuseur2": tv.get("diffuseur2", ""),
            "logo1": tv.get("logo1", ""),
            "logo2": tv.get("logo2", ""),
            "footao_game": tv.get("footao_game", ""),
            "footao_datetime": tv.get("footao_datetime", ""),
            "footao_competition": tv.get("footao_competition", ""),
        }


class RoyalFootLastResultSensor(_FormMixin, RoyalFootBaseSensor):
    """Capteur : dernier résultat (« Lyon 2-1 Nice ») + 5 derniers matchs en attributs."""

    _attr_icon = "mdi:scoreboard"
    _unrecorded_attributes = frozenset(
        {"last_matches", "opponent_logo", "team_logo", "home_logo", "away_logo",
         "home_form", "away_form"}
    )

    def __init__(self, coordinator, entry, team_name) -> None:
        """Initialise."""
        super().__init__(coordinator, entry, team_name, "last_result")
        self._attr_name = f"{team_name} — Dernier résultat"

    def _last_matches(self, count: int) -> list[dict]:
        return self.coordinator.card_last_matches(count)

    def _last(self) -> dict | None:
        done = self._last_matches(1)
        return done[-1] if done else None

    @property
    def native_value(self) -> str | None:
        """Retourne le dernier résultat sous la forme « Lyon 2-1 Nice »."""
        m = self._last()
        if not m:
            return None
        return f"{m['home']['name']} {m['home']['score']}-{m['away']['score']} {m['away']['name']}"

    def _form_entry(self, m: dict) -> dict:
        team_id = self._subject()[0]
        at_home = m["home"]["id"] == team_id
        opp = m["away"] if at_home else m["home"]
        return {
            "result": result_for(m, team_id) or "?",  # V / N / D
            "opponent": opp["name"],
            "opponent_logo": opp["logo"],
            "opponent_level": opp.get("level"),
            "home_team": m["home"]["name"],
            "away_team": m["away"]["name"],
            "home_score": m["home"]["score"],
            "away_score": m["away"]["score"],
            "home_pens": (m.get("shootout") or {}).get("home"),
            "away_pens": (m.get("shootout") or {}).get("away"),
            "at_home": at_home,
            "date": m["kickoff"].isoformat(),
        }

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return self._flag_selection(self._attrs())

    def _attrs(self) -> dict[str, Any]:
        """Expose le dernier match et les 5 derniers résultats."""
        m = self._last()
        attrs = self._match_attrs(m) if m else {}
        attrs["team"] = self._subject()[1]
        if m:
            # Popup de la carte (forme + compositions du match terminé)
            attrs["home_form"] = self._team_form(m["home"]["id"])
            attrs["away_form"] = self._team_form(m["away"]["id"])
            attrs["event_id"] = m["id"]
            attrs["league_code"] = self.coordinator.league_code
        attrs["result"] = result_for(m, self._subject()[0]) if m else None
        attrs["last_matches"] = [
            self._form_entry(x) for x in self._last_matches(5)
        ]
        attrs["form"] = [e["result"] for e in attrs["last_matches"]]
        return attrs


class _SelectionMixin:
    """Fait décrire à un capteur l'équipe choisie via l'entité select (et non l'équipe suivie)."""

    def _subject(self) -> tuple[str, str]:
        c = self.coordinator
        return str(c.selected_team_id), c.selected_team_name()

    @property
    def extra_state_attributes(self) -> dict:
        attrs = dict(super().extra_state_attributes or {})
        attrs["selection"] = True  # repère : équipe choisie par clic, pas une équipe favorite
        return attrs


class RoyalFootSelectionNextMatchSensor(_SelectionMixin, RoyalFootNextMatchSensor):
    """Prochain match de l'équipe sélectionnée (mêmes attributs que le capteur « Prochain match »)."""

    def __init__(self, coordinator, entry, team_name) -> None:
        """Initialise."""
        RoyalFootBaseSensor.__init__(self, coordinator, entry, team_name, "sel_next_match")
        self._attr_name = f"{self._league_name} — Sélection · Prochain match"

    def _next(self) -> dict | None:
        return self.coordinator.card_next_match_for(self.coordinator.selected_team_id)


class RoyalFootSelectionLastResultSensor(_SelectionMixin, RoyalFootLastResultSensor):
    """Derniers résultats de l'équipe sélectionnée (mêmes attributs que « Dernier résultat »)."""

    def __init__(self, coordinator, entry, team_name) -> None:
        """Initialise."""
        RoyalFootBaseSensor.__init__(self, coordinator, entry, team_name, "sel_last_result")
        self._attr_name = f"{self._league_name} — Sélection · Dernier résultat"

    def _last_matches(self, count: int) -> list[dict]:
        return self.coordinator.card_last_matches_for(self.coordinator.selected_team_id, count)


def _ranked_entries(standings: dict) -> list[tuple[int, dict, dict]]:
    """Entrées du classement triées par rang : [(rang, entrée, stats)].

    Pour le football, les entrées sont sous children[0].standings.entries.
    """
    entries = (
        (standings.get("children") or [{}])[0].get("standings", {}).get("entries", [])
    )
    ranked = []
    for index, entry in enumerate(entries, 1):
        stats = {s.get("name"): s.get("value") for s in entry.get("stats", [])}
        try:
            rank = int(stats.get("rank") or index)
        except (TypeError, ValueError):
            rank = index
        ranked.append((rank, entry, stats))
    return sorted(ranked, key=lambda item: item[0])


def _int(value: Any) -> int:
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return 0


class RoyalFootStandingsSensor(RoyalFootBaseSensor):
    """Capteur : classement complet de la ligue."""

    _attr_icon = "mdi:trophy"
    _unrecorded_attributes = frozenset({"table"})

    def __init__(self, coordinator, entry, team_name) -> None:
        """Initialise."""
        super().__init__(coordinator, entry, team_name, "standings")
        league_name = LEAGUES.get(entry.data.get("league", ""), {}).get("name", "Ligue")
        self._attr_name = f"{league_name} — Classement"

    @property
    def native_value(self) -> int | None:
        """Position de l'équipe suivie (favorite ou sélectionnée) dans le classement."""
        standings = self.coordinator.data.get("standings")
        if not standings:
            return None
        return self._find_team_position(standings)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose le classement complet."""
        standings = self.coordinator.data.get("standings")
        if not standings:
            return {}
        return {"league": self._league_name, "table": self._extract_table(standings)}

    def _find_team_position(self, standings: dict) -> int | None:
        """Trouve la position de l'équipe dans le classement."""
        try:
            for rank, entry, _stats in _ranked_entries(standings):
                if str(entry.get("team", {}).get("id")) == str(self.coordinator.team_id):
                    return rank
        except Exception:  # noqa: BLE001
            pass
        return None

    def _extract_table(self, standings: dict) -> list[dict]:
        """Extrait le tableau de classement complet (format lu par les cartes)."""
        try:
            table = []
            for rank, entry, stats in _ranked_entries(standings):
                team = entry.get("team", {})
                note = entry.get("note") or {}  # zone : Ligue des champions, relégation...
                goal_diff = _int(stats.get("pointDifferential"))
                table.append({
                    "rank": rank,
                    "position": rank,
                    "team": display_name(team.get("displayName")),
                    "logo": team_logo(team) if team.get("id") else "",
                    "zone": note.get("color"),
                    "zone_desc": note.get("description"),
                    "points": _int(stats.get("points")),
                    "played": _int(stats.get("gamesPlayed")),
                    "wins": _int(stats.get("wins")),
                    "draws": _int(stats.get("ties")),
                    "losses": _int(stats.get("losses")),
                    "goal_diff": goal_diff,
                    "gd": goal_diff,
                })
            return table
        except Exception:  # noqa: BLE001
            return []


class RoyalFootLeadersSensor(RoyalFootBaseSensor):
    """Capteur : top 10 des buteurs et top 10 des passeurs de la compétition."""

    _attr_icon = "mdi:soccer"
    _unrecorded_attributes = frozenset({"scorers", "assisters", "missing_photos"})

    def __init__(self, coordinator, entry, team_name) -> None:
        """Initialise."""
        super().__init__(coordinator, entry, team_name, "leaders")
        league_name = LEAGUES.get(entry.data.get("league", ""), {}).get("name", "Ligue")
        self._attr_name = f"{league_name} — Buteurs et passeurs"

    @property
    def native_value(self) -> str | None:
        """Meilleur buteur (nom et nombre de buts)."""
        top = (self.coordinator.leaders.get("scorers") or [None])[0]
        return f"{top['name']} ({top['value']})" if top else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Top 10 buteurs et passeurs (format lu par la carte)."""
        lead = self.coordinator.leaders
        return {
            "league": self._league_name,
            "scorers": logos.with_current(self.hass, lead.get("scorers", []) or []),
            "assisters": logos.with_current(self.hass, lead.get("assisters", []) or []),
            "source": lead.get("source", ""),
            "note": lead.get("note", ""),
            "updated": lead.get("updated"),
            # joueurs sans photo : déposer <nom-du-joueur>.png dans /config/www/royal_foot_tv/players/
            "missing_photos": sorted(
                {
                    r["name"]
                    for key in ("scorers", "assisters")
                    for r in lead.get(key, [])
                    if not r.get("photo")
                }
            ),
        }


class RoyalFootMatchdaySensor(RoyalFootBaseSensor):
    """Capteur : journée de championnat (date du prochain match) ; listes en attributs."""

    _attr_icon = "mdi:calendar-week"
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _unrecorded_attributes = frozenset(
        {"results", "upcoming", "matchdays", "results_round", "upcoming_round", "stage_raw"}
    )

    def __init__(self, coordinator, entry, team_name) -> None:
        """Initialise."""
        super().__init__(coordinator, entry, team_name, "matchday")
        league_name = LEAGUES.get(entry.data.get("league", ""), {}).get("name", "Ligue")
        self._attr_name = f"{league_name} — Journée"

    @property
    def native_value(self):
        """Date du premier match de la prochaine journée."""
        _, upcoming = self.coordinator.card_matchday()
        return upcoming[0]["kickoff"] if upcoming else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Derniers résultats et prochains matchs de la ligue avec diffuseurs TV."""
        results, upcoming = self.coordinator.card_matchday()
        results_round, upcoming_round = self.coordinator.card_rounds()
        groups, current = self.coordinator.card_matchdays()
        matchdays = [
            {
                "round": self.coordinator._round_of(g),
                "matches": [
                    compact(m, None if m["finished"] else self.coordinator.tv_for_match(m))
                    for m in g
                ],
            }
            for g in groups
        ]
        return {
            "league": self._league_name,
            "league_code": self.coordinator.league_code,
            "matchdays": matchdays,
            "current_index": current,
            "results_round": results_round,
            "upcoming_round": upcoming_round,
            "stage_raw": sorted({m.get("stage_text", "") for m in upcoming or results}),
            "results": [compact(m) for m in results],
            "upcoming": [compact(m, self.coordinator.tv_for_match(m)) for m in upcoming],
        }


class RoyalFootFormSensor(RoyalFootBaseSensor):
    """Capteur : forme récente de l'équipe (5 derniers matchs)."""

    _attr_icon = "mdi:chart-line"

    def __init__(self, coordinator, entry, team_name) -> None:
        """Initialise."""
        super().__init__(coordinator, entry, team_name, "form")
        self._attr_name = f"{team_name} — Forme"

    @property
    def native_value(self) -> str | None:
        """Retourne la forme sous forme de chaîne (ex: W W D L W)."""
        form = self.coordinator.data.get("team_form", [])
        return " ".join(form) if form else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose la liste détaillée."""
        return {"results": self.coordinator.data.get("team_form", [])}


class RoyalFootSyncStatusSensor(RoyalFootBaseSensor):
    """Capteur : état de synchronisation avec les sources."""

    _attr_icon = "mdi:cloud-sync"

    def __init__(self, coordinator, entry, team_name) -> None:
        """Initialise."""
        super().__init__(coordinator, entry, team_name, "sync_status")
        self._attr_name = f"{team_name} — Sync"

    @property
    def native_value(self) -> str:
        """Retourne l'état de synchronisation."""
        return self.coordinator.sync_status

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        source = getattr(self.coordinator, "source", None)
        api = getattr(source, "hl", None)
        return {
            "direct_en_pause": getattr(source, "live_paused", False),
            "requetes_highlightly_restantes": api.remaining if api else None,
        }


class RoyalFootQuotaSensor(SensorEntity):
    """Quota Highlightly du jour, lu en mémoire (ne consomme aucune requête)."""

    _attr_name = "Royal Foot TV Requêtes Highlightly restantes"
    _attr_unique_id = f"{DOMAIN}_highlightly_quota"
    _attr_icon = "mdi:counter"
    _attr_should_poll = True

    def __init__(self, api) -> None:
        self._api = api

    @property
    def native_value(self):
        return self._api.remaining

    @property
    def extra_state_attributes(self) -> dict:
        usage = self._api.usage()
        return {"envoyees_aujourd_hui": sum(usage.values()), "detail": usage}
