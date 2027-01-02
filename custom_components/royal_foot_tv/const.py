"""Constantes de l'intégration Royal Foot TV."""

DOMAIN = "royal_foot_tv"

# Ligues et compétitions supportées
# Ligues nationales françaises
LEAGUE_LIGUE1 = "ligue1"
LEAGUE_LIGUE2 = "ligue2"
LEAGUE_COUPE_DE_FRANCE = "coupe_de_france"  # coupe à élimination directe : pas de classement

# Autres ligues nationales
LEAGUE_PREMIER_LEAGUE = "premier_league"
LEAGUE_LALIGA = "laliga"
LEAGUE_BUNDESLIGA = "bundesliga"
LEAGUE_BUNDESLIGA2 = "bundesliga2"
LEAGUE_LIGA3 = "liga3"
LEAGUE_SERIE_A = "serie_a"
LEAGUE_LIGA_PORTUGAL = "liga_portugal"
LEAGUE_JUPILER_PRO = "jupiler_pro"

# Compétitions européennes
LEAGUE_UEFA_CL = "uefa_cl"  # Champions League
LEAGUE_UEFA_EL = "uefa_el"  # Europa League
LEAGUE_UEFA_CONF = "uefa_conf"  # Conference League

LEAGUES = {
        # Ligues nationales
    LEAGUE_LIGUE1: {"name": "Ligue 1", "code": "FRA.1", "rounds": 34, "country": "FRA"},
        LEAGUE_LIGUE2: {"name": "Ligue 2", "code": "FRA.2", "rounds": 38, "country": "FRA"},
        LEAGUE_COUPE_DE_FRANCE: {
            "name": "Coupe de France",
            "code": "fra.coupe_de_france",
            "country": "FRA",
            "standings": False,  # pas de tableau : on n'interroge pas l'endpoint classement
        },

        # Autres ligues nationales
        LEAGUE_PREMIER_LEAGUE: {"name": "Premier League", "code": "ENG.1", "rounds": 38, "country": "ENG"},
        LEAGUE_LALIGA: {"name": "LaLiga", "code": "ESP.1", "rounds": 38, "country": "ESP"},
        LEAGUE_BUNDESLIGA: {"name": "Bundesliga", "code": "GER.1", "rounds": 34, "country": "GER"},
        LEAGUE_BUNDESLIGA2: {"name": "2. Bundesliga", "code": "GER.2", "rounds": 34, "country": "GER"},
        LEAGUE_LIGA3: {"name": "3. Liga", "code": "GER.3", "rounds": 38, "country": "GER"},
        LEAGUE_SERIE_A: {"name": "Serie A", "code": "ITA.1", "rounds": 38, "country": "ITA"},
        LEAGUE_LIGA_PORTUGAL: {"name": "Liga Portugal", "code": "POR.1", "rounds": 34, "country": "POR"},
        LEAGUE_JUPILER_PRO: {"name": "Jupiler Pro League", "code": "BEL.1", "rounds": 30, "country": "BEL"},

        # Compétitions européennes
        LEAGUE_UEFA_CL: {"name": "UEFA Champions League", "code": "UEFA.CHAMPIONS", "rounds": 8, "country": "UEFA"},
        LEAGUE_UEFA_EL: {"name": "UEFA Europa League", "code": "UEFA.EUROPA", "rounds": 8, "country": "UEFA"},
        LEAGUE_UEFA_CONF: {"name": "UEFA Conference League", "code": "UEFA.EUROPA.CONF", "rounds": 6, "country": "UEFA"},
}

# Config flow
CONF_LEAGUE = "league"
CONF_LEAGUES = "leagues"  # Multiple leagues selection
CONF_TEAM_ID = "team_id"
CONF_TEAM_NAME = "team_name"
NO_TEAM = "__none__"  # valeur de l'option « Aucune équipe » dans l'assistant de configuration

# Light configuration
CONF_LIGHTS = "lights"
CONF_LIGHT_GOAL = "light_goal"
CONF_LIGHT_KICKOFF = "light_kickoff"
CONF_LIGHT_PREMATCH = "light_prematch"
CONF_LIGHT_RESTORE = "light_restore"

# Update intervals
UPDATE_INTERVAL_MINUTES = 5

# Intervalles de polling (secondes)
SCAN_INTERVAL_DEFAULT = 180       # 3 min au repos
SCAN_INTERVAL_LIVE = 60           # 1 min pendant un match
SCAN_INTERVAL_MATCHDAY = 300      # 5 min le jour d'un match (avant coup d'envoi)

# Cache
CACHE_TTL_DAYS = 7                # Durée de conservation des dernières données connues

# États de synchronisation
SYNC_STATUS_READY = "ready"
SYNC_STATUS_INITIALIZING = "initializing"
SYNC_STATUS_FETCHING = "fetching"
SYNC_STATUS_RATE_LIMITED = "rate_limited"
SYNC_STATUS_PROVIDER_UNAVAILABLE = "provider_unavailable"

# Événements HA
EVENT_GOAL = "royal_foot_tv_goal"
EVENT_KICKOFF = "royal_foot_tv_kickoff"
EVENT_MATCH_FINISHED = "royal_foot_tv_match_finished"
EVENT_RED_CARD = "royal_foot_tv_red_card"

# Cartes Lovelace fournies avec l'intégration (dossier frontend/)
CARDS_URL = "/royal_foot_tv_static/royal-foot-tv-cards.js"
CARDS_VERSION = "2.0.8"

# Rappels avant match
CONF_REMINDER_MINUTES = "reminder_minutes"
CONF_NOTIFY_SERVICE = "notify_service"
CONF_MESSAGE = "message"
DEFAULT_REMINDER_MINUTES = 30

# Notifications d'événements de match (même service de notification que le rappel)
CONF_NOTIFY_KICKOFF = "notify_kickoff"
CONF_NOTIFY_GOAL = "notify_goal"
CONF_NOTIFY_MATCH_END = "notify_match_end"
CONF_SILENCE_START = "silence_start"
CONF_SILENCE_END = "silence_end"
DEFAULT_MESSAGE = "⚽ {home} - {away} à {time} ({minutes} min) – {venue}"

# ─── Chaînes TV (footao.tv) ──────────────────────────────────────────────────
FOOTAO_PROG_URL = "https://www.footao.tv/programmetv.php?eq={eq}"
FOOTAO_CAL_URL = "https://www.footao.tv/tv-calendrier.php?e={eq}&c={comp}"
FOOTAO_TTL_SECONDS = 6 * 3600       # un club footao est rescanné au plus toutes les 6 h
FOOTAO_RETRY_SECONDS = 15 * 60      # nouvel essai après une erreur réseau
FOOTAO_TOLERANCE_HOURS = 3          # écart toléré entre horaire du calendrier et horaire footao
FOOTAO_DATA_KEY = f"{DOMAIN}_footao"  # clé hass.data du client partagé

SPRITE_POSITIONS = {
"b2":"0 -15px","b3":"0 -30px","b4":"0 -45px","b5":"0 -60px",
"b6":"0 -75px","b7":"0 -90px","b8":"0 -105px","b9":"0 -120px",
"b10":"0 -135px","bw":"0 -150px","b1":"0 -165px",
"mp":"0 -180px","m6":"0 -195px","w9":"0 -210px","t6":"0 -225px",
"c":"-60px 0","cs":"-60px -15px","cf":"-60px -30px",
"c36":"-60px -45px",
"cl1":"-60px -75px","cl2":"-60px -90px","cl3":"-60px -105px",
"cl4":"-60px -120px","cl5":"-60px -135px","cl6":"-60px -150px",
"cl7":"-60px -165px","mc":"-60px -180px","cst":"-60px -195px",
"rmd":"-60px -225px","rs":"-60px -240px",
"t1":"-120px 0","tm":"-120px -15px","tx":"-120px -30px",
"lc":"-120px -45px","tp":"-120px -60px",
"fr3":"-120px -75px","fr4":"-120px -90px","frO":"-120px -105px",
"fr3r":"-120px -120px","frs":"-120px -135px",
"fr2":"-120px -150px","lf":"-120px -180px",
"l":"-120px -195px","t7":"-120px -240px","sf":"-120px -255px",
"da":"-180px 0","d1":"-180px -15px","p":"-180px -30px",
"o":"-180px -45px","y":"-180px -60px","fb":"-180px -75px",
"tk":"-180px -90px","ti":"-180px -105px","tw":"-180px -120px",
"d":"-180px -135px","fi":"-180px -150px","ue":"-180px -165px",
"dp":"-180px -180px","ol":"-180px -210px",
"ps":"-180px -225px","as":"-180px -240px",
"bf":"-240px 0","bm":"-240px -15px","bl":"-240px -30px",
"bt":"-240px -45px","bv":"-240px -60px","ba":"-240px -75px",
"bn":"-240px -90px","bno":"-240px -105px",
"bd":"-240px -120px","by":"-240px -135px",
"blo":"-240px -150px","ss":"-240px -165px",
"l1p1":"-240px -180px","l1p2":"-240px -195px",
"l1p3":"-240px -210px","l1p4":"-240px -225px",
"l1p5":"-240px -240px","l1p6":"-240px -255px",
"d2":"-240px -210px","d3":"-240px -225px",
"d4":"-240px -240px","d5":"-240px -255px",
"e1":"-300px 0","e2":"-300px -15px","e3":"-300px -30px",
"e4":"-300px -45px","e5":"-300px -60px","e6":"-300px -75px",
"e7":"-300px -90px","e8":"-300px -105px",
"e9":"-300px -120px","e36":"-300px -135px",
"ep":"-300px -150px","ma":"-300px -165px",
"tb":"-300px -180px","tr":"-300px -195px",
"mo":"-300px -210px","na":"-300px -225px",
"vi":"-300px -240px","we":"-300px -255px",
"r1":"-360px 0",
"l1p11":"-360px -15px",
"l1p7":"-360px -30px",
"l1p8":"-360px -45px",
"l1p9":"-360px -60px",
"l1p10":"-360px -75px",
"r2":"-360px -15px",
"r3":"-360px -30px",
"r4":"-360px -45px",
"r5":"-360px -60px",
"cl8":"-360px -90px",
"cl9":"-360px -105px",
"cl10":"-360px -120px",
"cl11":"-360px -135px",
"cl12":"-360px -150px",
"cl13":"-360px -165px",
"cl14":"-360px -180px",
"cl15":"-360px -195px",
"cl16":"-360px -210px",
"cl17":"-360px -225px",
"cl18":"-360px -240px",
"cl19":"-360px -255px",
}

SPRITE_DEFAULT    = "-180px -90px"
SPRITE_BASE_STYLE = "background: url(https://www.footao.tv/i.png?h=4) no-repeat; background-position: {pos};"


def device_name(team_name: str) -> str:
    """Nom de l'appareil : « Royal Foot TV · <équipe> », ou « Royal Foot TV » sans équipe suivie."""
    return f"Royal Foot TV · {team_name}" if team_name else "Royal Foot TV"
