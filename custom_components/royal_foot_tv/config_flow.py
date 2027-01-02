"""Config flow pour l'intégration Royal Foot TV."""
from __future__ import annotations

import logging
from typing import Any

import aiohttp

import voluptuous as vol

from homeassistant.components.file_upload import process_uploaded_file

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    DateTimeSelector,
    FileSelector,
    FileSelectorConfig,
    BooleanSelector,
    EntitySelector,
    EntitySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
    TimeSelector,
)

from .sources import make_source
from .logo_import import import_file
from homeassistant.util import dt as dt_util

from . import corrections
from .const import (
    CONF_LEAGUE,
    CONF_LIGHT_GOAL,
    CONF_LIGHT_KICKOFF,
    CONF_LIGHT_PREMATCH,
    CONF_LIGHT_RESTORE,
    CONF_LIGHTS,
    CONF_MESSAGE,
    CONF_NOTIFY_GOAL,
    CONF_NOTIFY_KICKOFF,
    CONF_NOTIFY_MATCH_END,
    CONF_NOTIFY_SERVICE,
    CONF_REMINDER_MINUTES,
    CONF_SILENCE_END,
    CONF_SILENCE_START,
    CONF_TEAM_ID,
    CONF_TEAM_NAME,
    DEFAULT_MESSAGE,
    DEFAULT_REMINDER_MINUTES,
    DOMAIN,
    NO_TEAM,
    LEAGUE_BUNDESLIGA,
    LEAGUE_BUNDESLIGA2,
    LEAGUE_LIGA3,
    LEAGUE_COUPE_DE_FRANCE,
    LEAGUE_JUPILER_PRO,
    LEAGUE_LALIGA,
    LEAGUE_LIGA_PORTUGAL,
    LEAGUE_LIGUE1,
    LEAGUE_LIGUE2,
    LEAGUE_PREMIER_LEAGUE,
    LEAGUE_SERIE_A,
    LEAGUE_UEFA_CL,
    LEAGUE_UEFA_CONF,
    LEAGUE_UEFA_EL,
    LEAGUES,
)

_LOGGER = logging.getLogger(__name__)


class RoyalFootConfigFlow(ConfigFlow, domain=DOMAIN):
    """Gère le flux de configuration en 3 étapes : ligue → équipe → confirmation."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialise le flux."""
        self._league: str | None = None
        self._teams: list[dict] = []

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Point d'entrée : ajouter une compétition ou ouvrir la gestion générale."""
        return self.async_show_menu(
            step_id="user",
            menu_options=["competition", "management"],
        )

    async def async_step_management(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Crée l'entrée globale indépendante des compétitions."""
        await self.async_set_unique_id(f"{DOMAIN}_management")
        self._abort_if_unique_id_configured()
        return self.async_create_entry(
            title="Royal Foot TV — Gestion générale",
            data={"management_only": True},
        )

    async def async_step_competition(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Étape 1 : choix de la ligue."""
        if user_input is not None:
            self._league = user_input[CONF_LEAGUE]
            self._extra = {
                "api_key": user_input.get("api_key", "").strip(),
                "highlightly_key": user_input.get("highlightly_key", "").strip(),
                "footao": user_input.get("footao", True),
            }
            self._teams = []
            return await self.async_step_team()

        # Organise les ligues par catégorie
        league_options = []

        # Ligues nationales françaises
        league_options.append(
            SelectOptionDict(
                value=LEAGUE_LIGUE1,
                label=f"🇫🇷 {LEAGUES[LEAGUE_LIGUE1]['name']}"
            )
        )
        league_options.append(
            SelectOptionDict(
                value=LEAGUE_LIGUE2,
                label=f"🇫🇷 {LEAGUES[LEAGUE_LIGUE2]['name']}"
            )
        )

        # Coupe nationale
        league_options.append(
            SelectOptionDict(
                value=LEAGUE_COUPE_DE_FRANCE,
                label=f"🇫🇷 {LEAGUES[LEAGUE_COUPE_DE_FRANCE]['name']}"
            )
        )

        # Autres ligues nationales
        other_leagues = [
            (LEAGUE_PREMIER_LEAGUE, "🇬🇧"),
            (LEAGUE_LALIGA, "🇪🇸"),
            (LEAGUE_BUNDESLIGA, "🇩🇪"),
            (LEAGUE_BUNDESLIGA2, "🇩🇪"),
            (LEAGUE_LIGA3, "🇩🇪"),
            (LEAGUE_SERIE_A, "🇮🇹"),
            (LEAGUE_LIGA_PORTUGAL, "🇵🇹"),
            (LEAGUE_JUPILER_PRO, "🇧🇪"),
        ]
        for league_key, flag in other_leagues:
            league_options.append(
                SelectOptionDict(
                    value=league_key,
                    label=f"{flag} {LEAGUES[league_key]['name']}"
                )
            )

        # Compétitions européennes
        league_options.append(
            SelectOptionDict(
                value=LEAGUE_UEFA_CL,
                label=f"🇪🇺 {LEAGUES[LEAGUE_UEFA_CL]['name']}"
            )
        )
        league_options.append(
            SelectOptionDict(
                value=LEAGUE_UEFA_EL,
                label=f"🇪🇺 {LEAGUES[LEAGUE_UEFA_EL]['name']}"
            )
        )
        league_options.append(
            SelectOptionDict(
                value=LEAGUE_UEFA_CONF,
                label=f"🇪🇺 {LEAGUES[LEAGUE_UEFA_CONF]['name']}"
            )
        )

        previous = {}
        for entry in self._async_current_entries():
            previous.update({k: v for k, v in entry.data.items() if v})
        schema = vol.Schema(
            {
                vol.Optional("api_key", default=previous.get("api_key", "")): str,
                vol.Optional("highlightly_key", default=previous.get("highlightly_key", "")): str,
                vol.Optional("footao", default=True): bool,
                vol.Required(CONF_LEAGUE): SelectSelector(
                    SelectSelectorConfig(
                        options=league_options,
                        mode=SelectSelectorMode.LIST,
                    )
                )
            }
        )
        return self.async_show_form(
            step_id="competition",
            data_schema=schema,
            description_placeholders={
                "supported_leagues": "Ligue 1, Ligue 2, Champions League, Europa League, Conference League"
            },
        )

    async def async_step_team(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Étape 2 : choix de l'équipe."""
        errors: dict[str, str] = {}

        if user_input is not None:
            team_id = user_input[CONF_TEAM_ID]
            if team_id == NO_TEAM:
                # Option « Aucune équipe » : on suit seulement la compétition
                team_id, team_name = "", ""
                await self.async_set_unique_id(f"{self._league}_all")
                title = LEAGUES[self._league]["name"]
            else:
                team_name = next(
                    (t["name"] for t in self._teams if t["id"] == team_id), team_id
                )
                # Évite les doublons ligue+équipe
                await self.async_set_unique_id(f"{self._league}_{team_id}")
                title = f"{team_name} ({LEAGUES[self._league]['name']})"
            self._abort_if_unique_id_configured()

            return self.async_create_entry(
                title=title,
                data={
                    CONF_LEAGUE: self._league,
                    CONF_TEAM_ID: team_id,
                    CONF_TEAM_NAME: team_name,
                    **self._extra,
                },
            )

        # Charge la liste des équipes si pas encore fait
        if not self._teams:
            try:
                self._teams = await self._fetch_teams()
            except Exception:  # noqa: BLE001
                errors["base"] = "cannot_connect"

        if errors or not self._teams:
            return self.async_show_form(
                step_id="team",
                data_schema=vol.Schema({}),
                errors=errors,
            )

        schema = vol.Schema(
            {
                vol.Required(CONF_TEAM_ID): SelectSelector(
                    SelectSelectorConfig(
                        options=[
                            SelectOptionDict(
                                value=NO_TEAM,
                                label="⏭️ Ignorer — suivre seulement la compétition (sans équipe favorite)",
                            ),
                            *(
                                SelectOptionDict(value=t["id"], label=t["name"])
                                for t in sorted(self._teams, key=lambda x: x["name"])
                            ),
                        ],
                        mode=SelectSelectorMode.LIST,
                    )
                )
            }
        )
        return self.async_show_form(step_id="team", data_schema=schema)

    async def _fetch_teams(self) -> list[dict]:
        """Liste des équipes de la compétition, selon la source active."""
        assert self._league is not None
        source = make_source(self.hass, {**self._extra, CONF_LEAGUE: self._league})
        return [
            {"id": str(t["id"]), "name": t["displayName"]}
            for t in await source.teams()
        ]

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        """Retourne le flux d'options."""
        return RoyalFootOptionsFlow()


class RoyalFootOptionsFlow(OptionsFlow):
    """Options : réglages par compétition ou gestion globale des écussons."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Menu adapté au type d'entrée."""
        if self.config_entry.data.get("management_only"):
            return self.async_show_menu(step_id="init", menu_options=["logos", "match"])
        return self.async_show_menu(step_id="init", menu_options=["settings", "keys"])

    async def async_step_keys(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Modifie les clés API sans recréer la compétition."""
        names = ("api_key", "highlightly_key")
        if user_input is not None:
            keys = {name: user_input.get(name, "").strip() for name in names}
            if user_input.get("toutes", False):
                entries = self.hass.config_entries.async_entries(DOMAIN)
            else:
                entries = [self.config_entry]
            for entry in entries:
                if not entry.data.get("management_only"):
                    # l'écouteur de mise à jour recharge la compétition modifiée
                    self.hass.config_entries.async_update_entry(
                        entry, data={**entry.data, **keys})
            return self.async_create_entry(data=dict(self.config_entry.options))

        field = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))
        schema = vol.Schema({
            **{vol.Optional(name, description={
                "suggested_value": self.config_entry.data.get(name, "")}): field
               for name in names},
            vol.Required("toutes", default=True): BooleanSelector(),
        })
        return self.async_show_form(step_id="keys", data_schema=schema)

    async def async_step_match(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Corrige l'horaire ou le stade d'un match à venir."""
        if user_input is not None:
            date = None
            if user_input.get("date"):
                date = dt_util.parse_datetime(user_input["date"])
                if date and date.tzinfo is None:
                    date = date.replace(tzinfo=dt_util.DEFAULT_TIME_ZONE)
            await corrections.save(
                self.hass, user_input["match"], date,
                user_input.get("stade", "").strip(), user_input.get("supprimer", False),
            )
            for coordinator in self.hass.data.get(DOMAIN, {}).values():
                await coordinator.async_request_refresh()
            return self.async_abort(reason="corrected")

        found = []
        limit = dt_util.utcnow().strftime("%Y-%m-%dT%H:%MZ")
        for coordinator in self.hass.data.get(DOMAIN, {}).values():
            source = coordinator.source
            upcoming = sorted(
                (e for e in getattr(source, "last_events", [])
                 if not e["status"]["type"]["completed"] and e["date"] > limit),
                key=lambda e: e["date"])[:40]
            for e in upcoming:
                home, away = (c["team"]["displayName"] for c in e["competitions"][0]["competitors"])
                when = dt_util.as_local(dt_util.parse_datetime(e["date"].replace("Z", "+00:00")))
                league = LEAGUES[source.league_id]["name"]
                found.append((e["date"], {
                    "value": corrections.key_of(source.league_id, e),
                    "label": f"{league} · {when:%d/%m %H:%M} · {home} - {away}",
                }))
        options = [o for _, o in sorted(found, key=lambda x: x[0])]
        if not options:
            return self.async_abort(reason="aucun_match")
        schema = vol.Schema({
            vol.Required("match"): SelectSelector(
                SelectSelectorConfig(options=options, mode=SelectSelectorMode.DROPDOWN)),
            vol.Optional("date"): DateTimeSelector(),
            vol.Optional("stade"): str,
            vol.Optional("supprimer", default=False): bool,
        })
        return self.async_show_form(step_id="match", data_schema=schema)

    async def async_step_logos(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Image ou zip de logos choisi depuis le téléphone."""
        errors: dict[str, str] = {}
        if user_input is not None:
            folder = self.hass.config.path("www", "royal_foot_tv", "logos")

            def run() -> int:
                with process_uploaded_file(self.hass, user_input["fichier"]) as path:
                    return import_file(path, folder, user_input.get("club", ""))

            try:
                count = await self.hass.async_add_executor_job(run)
            except Exception:  # noqa: BLE001
                _LOGGER.exception("Import de logos impossible")
                count = 0
            if count:
                for coordinator in self.hass.data.get(DOMAIN, {}).values():
                    await coordinator.async_request_refresh()
                return self.async_abort(reason="imported", description_placeholders={"count": str(count)})
            errors["base"] = "aucun_logo"

        schema = vol.Schema({
            vol.Required("fichier"): FileSelector(
                FileSelectorConfig(accept=".zip,.png,.jpg,.jpeg,.svg,.webp")
            ),
            vol.Optional("club"): str,
        })
        return self.async_show_form(step_id="logos", data_schema=schema, errors=errors)

    async def async_step_settings(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Affiche les options disponibles."""
        if user_input is not None:
            return self.async_create_entry(data=user_input)

        # Services notify.* disponibles sur l'instance
        notify_services = sorted(self.hass.services.async_services().get("notify", {}))
        opts = self.config_entry.options

        schema = vol.Schema(
            {
                vol.Optional(
                    CONF_NOTIFY_SERVICE,
                    description={"suggested_value": opts.get(CONF_NOTIFY_SERVICE)},
                ): SelectSelector(
                    SelectSelectorConfig(
                        options=notify_services,
                        mode=SelectSelectorMode.DROPDOWN,
                        custom_value=True,
                    )
                ),
                vol.Required(
                    CONF_REMINDER_MINUTES,
                    default=opts.get(CONF_REMINDER_MINUTES, DEFAULT_REMINDER_MINUTES),
                ): NumberSelector(
                    NumberSelectorConfig(
                        min=5,
                        max=1440,
                        step=5,
                        unit_of_measurement="min",
                        mode=NumberSelectorMode.BOX,
                    )
                ),
                vol.Required(
                    CONF_MESSAGE, default=opts.get(CONF_MESSAGE, DEFAULT_MESSAGE)
                ): TextSelector(TextSelectorConfig(type=TextSelectorType.TEXT)),
                # Notifications d'événements (même service de notification que le rappel)
                vol.Required(
                    CONF_NOTIFY_KICKOFF, default=opts.get(CONF_NOTIFY_KICKOFF, False)
                ): BooleanSelector(),
                vol.Required(
                    CONF_NOTIFY_GOAL, default=opts.get(CONF_NOTIFY_GOAL, False)
                ): BooleanSelector(),
                vol.Required(
                    CONF_NOTIFY_MATCH_END, default=opts.get(CONF_NOTIFY_MATCH_END, False)
                ): BooleanSelector(),
                vol.Optional(
                    CONF_SILENCE_START,
                    description={"suggested_value": opts.get(CONF_SILENCE_START)},
                ): TimeSelector(),
                vol.Optional(
                    CONF_SILENCE_END,
                    description={"suggested_value": opts.get(CONF_SILENCE_END)},
                ): TimeSelector(),
                # Lumières : Philips Hue, Ambilight (Philips TV), toute entité light
                vol.Optional(
                    CONF_LIGHTS,
                    description={"suggested_value": opts.get(CONF_LIGHTS)},
                ): EntitySelector(EntitySelectorConfig(domain="light", multiple=True)),
                vol.Required(
                    CONF_LIGHT_KICKOFF, default=opts.get(CONF_LIGHT_KICKOFF, True)
                ): BooleanSelector(),
                vol.Required(
                    CONF_LIGHT_GOAL, default=opts.get(CONF_LIGHT_GOAL, True)
                ): BooleanSelector(),
                vol.Required(
                    CONF_LIGHT_PREMATCH, default=opts.get(CONF_LIGHT_PREMATCH, 0)
                ): NumberSelector(
                    NumberSelectorConfig(
                        min=0,
                        max=240,
                        step=5,
                        unit_of_measurement="min",
                        mode=NumberSelectorMode.BOX,
                    )
                ),
                vol.Required(
                    CONF_LIGHT_RESTORE, default=opts.get(CONF_LIGHT_RESTORE, True)
                ): BooleanSelector(),
            }
        )
        return self.async_show_form(step_id="settings", data_schema=schema)