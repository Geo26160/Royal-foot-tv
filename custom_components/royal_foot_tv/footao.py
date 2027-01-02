"""Récupération des chaînes TV sur footao.tv.

Ce module scrape footao.tv à la demande et garde le résultat en cache : le coordinateur
Le calendrier y associe ensuite la chaîne de chaque match (équipe + horaire).

Deux structures HTML coexistent sur footao :
 - matchs « riches » (schema.org) : <a class="rc"><span itemprop="name">Nom</span></a>
 - matchs « simples » (amicaux...) : <a class="rc">Nom directement</a>
Le parseur gère les deux cas ; on conserve jusqu'à deux chaînes par match.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
import time
import unicodedata
from datetime import datetime, timedelta
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.parse import quote

import aiohttp

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.util import dt as dt_util

from .logos import match_key
from .const import (
    FOOTAO_CAL_URL,
    FOOTAO_PROG_URL,
    FOOTAO_RETRY_SECONDS,
    FOOTAO_TOLERANCE_HOURS,
    FOOTAO_TTL_SECONDS,
    SPRITE_BASE_STYLE,
    SPRITE_DEFAULT,
    SPRITE_POSITIONS,
)

_LOGGER = logging.getLogger(__name__)

HEADERS = {"User-Agent": "RoyalFootTV/2.0.8 (+https://github.com/Geo26160/Royal-foot-tv)"}

# Heure à laquelle footao passe au jour suivant : avant, « Aujourd'hui » = la veille
FOOTAO_DAY_ROLLOVER_HOUR = 6


def _footao_today() -> datetime:
    """Date « Aujourd'hui » telle que footao l'affiche (bascule tardive après minuit)."""
    now = datetime.now()
    return now - timedelta(days=1) if now.hour < FOOTAO_DAY_ROLLOVER_HOUR else now


# Compétitions utilisées en fallback (tv-calendrier.php)
COMPETITIONS_FALLBACK = [
    "Ligue 1",
    "Ligue 2",
    "Coupe de France",
    "Ligue des Champions",
    "Ligue Europa",
    "Ligue Conference",
    "Coupe du Monde 2026",
    "Amical",
    "Bundesliga",
    "Premier League",
    "Serie A",
    "Liga",
]

# Mots-clés acceptés pour filtrer les compétitions (programmetv / pages dédiées)
COMPETITIONS_AUTORISEES = [
    "allemagne",  # ex. « D2 Championnat Allemagne »
    "amical",
    "bundesliga",
    "champions league",
    "conference league",
    "coupe de france",
    "coupe du monde",
    "europa league",
    "liga",
    "ligue 1",
    "ligue 2",
    "ligue conférence",
    "ligue conference",
    "ligue des champions",
    "ligue des nations",
    "ligue europa",
    "nations league",
    "premier league",
    "serie a",
]

FILTRES_EXCLUS = [" Fém.", " Fém", "Féminin", " U20", " Espoirs", " U19", "U18", "U17", " U21", "-19", "-17"]

_RE_JS_REDIRECT = re.compile(
    r'window\.location\.(?:replace|href)\s*[=(]\s*["\']([^"\']+)["\']',
    re.IGNORECASE,
)


def _normalize(s: str) -> str:
    """Minuscules + suppression des accents pour comparaison insensible aux diacritiques."""
    return unicodedata.normalize("NFD", s.lower()).encode("ascii", "ignore").decode("ascii")


def get_sprite_style(css_class: str) -> str:
    parts = css_class.split() if css_class else []
    key = parts[1] if len(parts) > 1 else ""
    return SPRITE_BASE_STYLE.format(pos=SPRITE_POSITIONS.get(key, SPRITE_DEFAULT))


def competition_autorisee(comp_label: str) -> bool:
    if not comp_label:
        return True  # pas de label → on laisse passer
    cl = comp_label.lower()
    return any(kw in cl for kw in COMPETITIONS_AUTORISEES)


def detect_js_redirect(html: str) -> str | None:
    m = _RE_JS_REDIRECT.search(html)
    return m.group(1) if m else None


# ─── Parser HTML ─────────────────────────────────────────────────────────────
class FootaoProgParser(HTMLParser):
    """
    Parse programmetv.php?eq= et les pages dédiées.

    Deux structures de match coexistent :
      [Riche]  <a class="rc"><span itemprop="name">Nom <span class="agen">cat</span></span></a>
      [Simple] <a class="rc">Nom directement</a>  ← amicaux, certaines pages dédiées

    Dans les deux cas, <span class="ap"> suit et contient la compétition.
    Le flush est déclenché à la fermeture du span.ap.

    Si plusieurs <img class="im..."> précèdent le flush (plusieurs chaînes
    diffusant le même match), on conserve les deux premières : diffuseur1/img_class1
    et diffuseur2/img_class2.
    """

    def __init__(self):
        super().__init__()
        self.matches: list[dict] = []

        self._cur_date = ""
        self._cur_iso = ""

        self._in_h2 = False
        self._in_h2_a = False
        self._h2_href = ""

        self._in_time = False
        self._heure = ""

        self._img_alt1 = ""
        self._img_class1 = ""
        self._img_alt2 = ""
        self._img_class2 = ""

        self._in_rc = False  # dans <a class="rc">
        self._in_name_span = False  # dans <span itemprop="name"> (structure riche)
        self._in_agen = False  # dans <span class="agen"> (catégorie)
        self._match_name = ""
        self._match_href = ""

        self._in_ap = False  # dans <span class="ap"> (compétition)
        self._comp_label = ""

    def _parse_date_from_href(self, href: str) -> tuple[str, str]:
        jr = re.search(r"jr=(\d+)", href)
        ms = re.search(r"ms=(\d+)", href)
        an = re.search(r"an=(\d+)", href)
        v = re.search(r"[?&]v=([^&]+)", href)
        if jr and ms and an:
            iso = f"{an.group(1)}-{ms.group(1).zfill(2)}-{jr.group(1).zfill(2)}"
            label = v.group(1).replace("-", " ").capitalize() if v else iso
            return iso, label
        return "", ""

    def _flush_match(self) -> None:
        name = self._match_name.strip()
        comp = self._comp_label.strip()

        if not (self._cur_iso and self._heure and name):
            self._reset_match()
            return

        _LOGGER.debug(
            "Footao parser: candidat → '%s' [%s] (%s %s)",
            name, comp, self._cur_iso, self._heure,
        )

        if any(f in name for f in FILTRES_EXCLUS):
            _LOGGER.debug("Footao parser: ignoré (catégorie) → '%s'", name)
            self._reset_match()
            return

        if not competition_autorisee(comp):
            _LOGGER.debug("Footao parser: ignoré (compétition '%s') → '%s'", comp, name)
            self._reset_match()
            return

        dt_str = f"{self._cur_iso} {self._heure}:00"
        try:
            display = datetime.strptime(dt_str, "%Y-%m-%d %H:%M:%S") + timedelta(hours=3) > datetime.now()
        except ValueError:
            display = True

        clean_name = re.sub(r"\s*(Fém\.?|U\d{2})\s*", " ", name).strip()
        parts = [p.strip() for p in clean_name.split("·")]

        self.matches.append({
            "date": self._cur_date,
            "date_iso": self._cur_iso,
            "datetime": dt_str,
            "display": display,
            "heure": self._heure,
            "diffuseur1": self._img_alt1,
            "img_class1": self._img_class1,
            "diffuseur2": self._img_alt2,
            "img_class2": self._img_class2,
            "game": clean_name,
            "competition_label": comp,
            "domicile": parts[0] if parts else clean_name,
            "exterieur": parts[1] if len(parts) >= 2 else "",
        })
        self._reset_match()

    def _reset_match(self) -> None:
        self._heure = ""
        self._img_alt1 = ""
        self._img_class1 = ""
        self._img_alt2 = ""
        self._img_class2 = ""
        self._match_name = ""
        self._match_href = ""
        self._comp_label = ""

    def handle_starttag(self, tag, attrs):
        d = dict(attrs)
        css = d.get("class", "")

        if tag == "h2":
            self._in_h2 = True
            self._h2_href = ""

        elif tag == "a" and self._in_h2:
            self._in_h2_a = True
            self._h2_href = d.get("href", "")

        elif tag == "time":
            if self._match_name and not self._comp_label:
                self._reset_match()
            self._in_time = True
            self._heure = ""

        elif tag == "img" and "im" in css:
            alt = d.get("alt", "")
            for w in ["tv direct match", "match programme foot soir",
                      "foot programme soir", "match"]:
                alt = alt.replace(w, "")
            alt = alt.strip()
            css_str = css if isinstance(css, str) else " ".join(css)
            if not self._img_alt1:
                self._img_alt1 = alt
                self._img_class1 = css_str
            elif not self._img_alt2:
                self._img_alt2 = alt
                self._img_class2 = css_str
            # au-delà de deux chaînes, on ignore les suivantes

        elif tag == "a" and "rc" in css:
            self._in_rc = True
            self._match_href = d.get("href", "")
            self._match_name = ""

        elif tag == "span" and d.get("itemprop") == "name":
            self._in_name_span = True

        elif tag == "span" and "agen" in css:
            self._in_agen = True

        elif tag == "span" and "ap" in css:
            self._in_ap = True
            self._comp_label = ""

    def handle_endtag(self, tag):
        if tag == "h2":
            self._in_h2 = self._in_h2_a = False

        elif tag == "a":
            if self._in_h2:
                self._in_h2_a = False
            elif self._in_rc:
                self._in_rc = False

        elif tag == "time":
            self._in_time = False

        elif tag == "span":
            if self._in_agen:
                self._in_agen = False
            elif self._in_name_span:
                self._in_name_span = False
            elif self._in_ap:
                self._in_ap = False
                self._flush_match()

    def handle_data(self, data):
        text = data.strip()
        if not text:
            return

        if self._in_h2 and self._in_h2_a:
            if "aujourd" in text.lower():
                self._cur_iso = _footao_today().strftime("%Y-%m-%d")
                self._cur_date = "Aujourd'hui"
            elif "demain" in text.lower():
                self._cur_iso = (_footao_today() + timedelta(days=1)).strftime("%Y-%m-%d")
                self._cur_date = "Demain"
            else:
                iso, _ = self._parse_date_from_href(self._h2_href)
                if iso:
                    self._cur_iso = iso
                    self._cur_date = text
            return

        if self._in_time:
            if re.match(r"^\d{1,2}:\d{2}$", text):
                self._heure = text
            return

        if self._in_rc and self._in_name_span and not self._in_agen:
            self._match_name += text + " "
            return

        if self._in_rc and not self._in_name_span and not self._in_agen:
            self._match_name += text + " "
            return

        if self._in_agen:
            self._match_name += text + " "
            return

        if self._in_ap and not self._comp_label:
            self._comp_label = text
            return


# ─── Parser fallback (tv-calendrier.php) ─────────────────────────────────────
class FootaoCalParser(HTMLParser):
    """
    Fallback : parse tv-calendrier.php?e=&c=.
    La compétition est injectée via competition_label (connue à l'avance).

    Comme pour FootaoProgParser, on conserve jusqu'à deux chaînes par match
    (diffuseur1/img_class1 et diffuseur2/img_class2).
    """

    def __init__(self, competition_label: str = ""):
        super().__init__()
        self.matches: list[dict] = []
        self._competition_label = competition_label
        self._cur_date = self._cur_iso = self._heure = ""
        self._img_alt1 = self._img_class1 = ""
        self._img_alt2 = self._img_class2 = ""
        self._in_h2 = self._cap_h2 = self._in_link = False
        self._h2_href = ""

    def _parse_url(self, href):
        if "Aujourd'hui" in self._cur_date:
            return _footao_today().strftime("%Y-%m-%d"), "Aujourd'hui"
        if "Demain" in self._cur_date:
            return (_footao_today() + timedelta(days=1)).strftime("%Y-%m-%d"), "Demain"
        jr = re.search(r"jr=(\d+)", href)
        ms = re.search(r"ms=(\d+)", href)
        an = re.search(r"an=(\d+)", href)
        v = re.search(r"[?&]v=([^&]+)", href)
        if jr and ms and an:
            iso = f"{an.group(1)}-{ms.group(1).zfill(2)}-{jr.group(1).zfill(2)}"
            label = v.group(1).replace("-", " ").capitalize() if v else iso
            return iso, label
        return "", ""

    def handle_starttag(self, tag, attrs):
        d = dict(attrs)
        if tag == "h2":
            self._in_h2 = True
            self._h2_href = ""
            self._cap_h2 = False
        elif self._in_h2 and tag == "a":
            self._h2_href = d.get("href", "")
            self._cap_h2 = True
        elif tag == "img":
            alt = d.get("alt", "")
            for w in ["tv direct match", "match programme foot soir",
                      "foot programme soir", "match"]:
                alt = alt.replace(w, "")
            alt = alt.strip()
            css = d.get("class", "")
            css_str = css if isinstance(css, str) else " ".join(css)
            if not self._img_alt1:
                self._img_alt1 = alt
                self._img_class1 = css_str
            elif not self._img_alt2:
                self._img_alt2 = alt
                self._img_class2 = css_str
        elif tag == "a" and not self._in_h2:
            if "-chaine-tv-diffusion-heure" in d.get("href", ""):
                self._in_link = True

    def handle_endtag(self, tag):
        if tag == "h2":
            self._in_h2 = self._cap_h2 = False
        if tag == "a":
            self._in_link = self._cap_h2 = False

    def handle_data(self, data):
        text = data.strip()
        if not text:
            return
        if self._in_h2 and self._cap_h2 and self._h2_href:
            self._cur_date = text
            iso, label = self._parse_url(self._h2_href)
            if iso:
                self._cur_iso = iso
                self._cur_date = label
                self._heure = ""
            return
        if re.match(r"^\d{1,2}:\d{2}$", text) and not self._in_link:
            self._heure = text
            return
        if self._in_link and text and self._cur_iso and self._heure:
            if any(f in text for f in FILTRES_EXCLUS):
                return
            dt_str = f"{self._cur_iso} {self._heure}:00"
            try:
                display = datetime.strptime(dt_str, "%Y-%m-%d %H:%M:%S") > datetime.now()
            except ValueError:
                display = True
            parts = [p.strip() for p in text.split("·")]
            self.matches.append({
                "date": self._cur_date,
                "date_iso": self._cur_iso,
                "datetime": dt_str,
                "display": display,
                "heure": self._heure,
                "diffuseur1": self._img_alt1,
                "img_class1": self._img_class1,
                "diffuseur2": self._img_alt2,
                "img_class2": self._img_class2,
                "game": text,
                "competition_label": self._competition_label,
                "domicile": parts[0] if parts else text,
                "exterieur": parts[1] if len(parts) >= 2 else "",
            })
            # on repart de zéro pour le prochain match de la liste
            self._img_alt1 = self._img_class1 = ""
            self._img_alt2 = self._img_class2 = ""
            return




# ─── Clubs (clubs.json embarqué) ─────────────────────────────────────────────
def _read_clubs(path: Path) -> dict:
    """Lecture bloquante de clubs.json (à appeler dans l'executor)."""
    with open(path, encoding="utf-8") as f:
        return json.load(f)


# ─── Client ──────────────────────────────────────────────────────────────────
class FootaoClient:
    """Client footao.tv partagé par toutes les entrées de l'intégration.

    - un cache par club (clé = paramètre « eq » de footao) ;
    - un seul scrape à la fois, avec une courte pause entre deux clubs ;
    - en cas d'erreur réseau, les dernières données connues sont conservées.
    """

    def __init__(self, hass: HomeAssistant) -> None:
        self._hass = hass
        self._by_name: dict[str, str] = {}  # nom de club -> paramètre eq
        self._loaded = False
        # eq -> {"matches": [...], "next_try": monotonic}
        self._cache: dict[str, dict[str, Any]] = {}
        self._lock = asyncio.Lock()

    async def async_load_clubs(self) -> None:
        """Charge clubs.json (une seule fois) et indexe les clubs par nom."""
        if self._loaded:
            return
        path = Path(__file__).parent / "clubs.json"
        try:
            clubs = await self._hass.async_add_executor_job(_read_clubs, path)
        except (OSError, ValueError) as err:
            _LOGGER.warning("clubs.json illisible (%s) : noms affichés utilisés pour footao", err)
            clubs = {}
        for league_clubs in clubs.values():
            for club_key, cfg in league_clubs.items():
                self._by_name.setdefault(match_key(club_key), cfg.get("eq") or club_key)
        self._loaded = True

    def knows(self, team_id: str) -> bool:
        """Vrai si le club figure dans clubs.json."""
        return match_key(str(team_id)) in self._by_name

    def eq_for_team(self, team_id: str, fallback_name: str) -> str:
        """Paramètre eq footao du club (alias de clubs.json, sinon nom affiché)."""
        return self._by_name.get(match_key(fallback_name)) or fallback_name

    # --------------------------------------------------------------- lecture
    def matches_for(self, eq: str) -> list[dict]:
        """Matchs footao en cache pour ce club (peut être vide)."""
        return (self._cache.get(eq) or {}).get("matches", [])

    def tv_for(self, eqs: list[str], kickoff: datetime) -> dict[str, Any]:
        """Chaînes du match dont le coup d'envoi est proche de « kickoff » (UTC).

        « eqs » = clubs de ce match (domicile, extérieur) : un club ne jouant pas
        deux matchs à quelques heures d'écart, l'horaire suffit à les départager.
        """
        tolerance = timedelta(hours=FOOTAO_TOLERANCE_HOURS)
        for eq in eqs:
            for m in self.matches_for(eq):
                start = _local_dt(m.get("datetime"))
                if start is None or abs(start - kickoff) > tolerance:
                    continue
                return _tv_from_match(m)
        return {}

    # --------------------------------------------------------------- scraping
    async def async_refresh_many(self, eqs: list[str]) -> bool:
        """Met à jour les clubs dont le cache est périmé. True si des données ont changé."""
        changed = False
        async with self._lock:
            for eq in dict.fromkeys(eqs):
                entry = self._cache.get(eq)
                if entry and time.monotonic() < entry["next_try"]:
                    continue
                if await self._refresh_one(eq):
                    changed = True
                await asyncio.sleep(0.5)  # on ménage footao.tv
        return changed

    async def _refresh_one(self, eq: str) -> bool:
        session = async_get_clientsession(self._hass)
        matches = await self._fetch_and_parse_prog(session, eq)
        if not matches:
            matches = await self._fetch_fallback(session, eq)
        previous = self._cache.get(eq, {}).get("matches")
        if matches is None:  # erreur réseau : on garde l'ancien contenu, nouvel essai bientôt
            self._cache[eq] = {
                "matches": previous or [],
                "next_try": time.monotonic() + FOOTAO_RETRY_SECONDS,
            }
            return False
        # Footao peut retirer de sa page un match proche (ou en changer la présentation) :
        # on ne perd jamais une chaîne déjà connue tant que le match n'a pas eu lieu.
        kept = _known_missing(previous or [], matches)
        if kept:
            _LOGGER.info(
                "Footao : %s — %d match(s) absent(s) de la page, chaîne conservée (%s)",
                eq, len(kept), ", ".join(str(m.get("game") or m.get("datetime")) for m in kept),
            )
        matches = sorted(matches + kept, key=lambda m: m["datetime"])
        self._cache[eq] = {
            "matches": matches,
            "next_try": time.monotonic() + FOOTAO_TTL_SECONDS,
        }
        _LOGGER.debug("Footao : %s -> %d match(s)", eq, len(matches))
        return matches != previous

    async def _fetch_html(self, session: aiohttp.ClientSession, url: str) -> str | None:
        try:
            async with session.get(
                url, headers=HEADERS, timeout=aiohttp.ClientTimeout(total=15)
            ) as resp:
                if resp.status != 200:
                    _LOGGER.warning("footao %s -> HTTP %s", url, resp.status)
                    return None
                return await resp.text()
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            _LOGGER.warning("Erreur footao %s : %s", url, err)
            return None

    async def _fetch_and_parse_prog(
        self, session: aiohttp.ClientSession, eq: str
    ) -> list[dict] | None:
        """programmetv.php?eq= avec suivi de la redirection JS. None = erreur réseau.

        eq peut contenir plusieurs alias séparés par « | » : footao.tv les accepte
        tels quels dans le paramètre.
        """
        html = await self._fetch_html(session, FOOTAO_PROG_URL.format(eq=quote(eq, safe="")))
        if html is None:
            return None
        redirect = detect_js_redirect(html)
        if redirect:
            html = await self._fetch_html(session, redirect)
            if html is None:
                return None
        parser = FootaoProgParser()
        parser.feed(html)
        return parser.matches

    async def _fetch_fallback(
        self, session: aiohttp.ClientSession, eq: str
    ) -> list[dict] | None:
        """Repli : tv-calendrier.php pour chaque compétition (club sans page dédiée)."""
        found: list[dict] = []
        reached = False
        for comp in COMPETITIONS_FALLBACK:
            url = FOOTAO_CAL_URL.format(eq=quote(eq, safe=""), comp=quote(comp, safe=""))
            html = await self._fetch_html(session, url)
            if html is None:
                continue
            reached = True
            p = FootaoCalParser(competition_label=comp)
            p.feed(html)
            found.extend(p.matches)
        return found if (found or reached) else None


def _has_channel(m: dict) -> bool:
    return bool((m.get("diffuseur1") or "").strip() or (m.get("diffuseur2") or "").strip())


def _known_missing(old: list[dict], new: list[dict]) -> list[dict]:
    """Matchs à venir de l'ancien cache, avec chaîne, que la nouvelle page ne donne plus."""
    tolerance = timedelta(hours=FOOTAO_TOLERANCE_HOURS)
    limit = dt_util.now() - timedelta(hours=4)  # un match fini depuis longtemps n'a plus d'intérêt
    kept: list[dict] = []
    for o in old:
        start = _local_dt(o.get("datetime"))
        if start is None or start < limit or not _has_channel(o):
            continue
        covered = False
        for n in new:
            n_start = _local_dt(n.get("datetime"))
            if n_start is not None and abs(n_start - start) <= tolerance and _has_channel(n):
                covered = True
                break
        if not covered:
            # match déplacé : la page le donne à une autre heure, on jette l'ancienne
            if any(n.get("game") == o.get("game") and (moved := _local_dt(n.get("datetime")))
                   and abs(moved - start) <= timedelta(days=3) for n in new):
                continue
            kept.append({**o, "kept": True})
    return kept


def _local_dt(value: Any) -> datetime | None:
    """Horaire footao (heure locale de Home Assistant) -> datetime avec fuseau."""
    parsed = dt_util.parse_datetime(str(value or ""))
    if parsed is None:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt_util.DEFAULT_TIME_ZONE)
    return parsed


def _tv_from_match(m: dict) -> dict[str, Any]:
    """Chaînes TV normalisées d'un match footao."""
    d1 = (m.get("diffuseur1") or "").strip()
    d2 = (m.get("diffuseur2") or "").strip()
    diffuseurs = list(dict.fromkeys(d for d in (d1, d2) if d))
    return {
        "diffuseurs": diffuseurs,
        "diffuseurs_texte": " / ".join(diffuseurs) if diffuseurs else "",
        "diffuseur1": d1,
        "diffuseur2": d2,
        "logo1": get_sprite_style(m["img_class1"]) if m.get("img_class1") else "",
        "logo2": get_sprite_style(m["img_class2"]) if m.get("img_class2") else "",
        "footao_game": m.get("game", ""),
        "footao_datetime": m.get("datetime", ""),
        "footao_competition": m.get("competition_label", ""),
    }
