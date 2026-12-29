"""Coupe de France : date, heure et stade depuis Wikipédia (texte sous licence CC BY-SA 4.0).

Lecture par l'API officielle MediaWiki, sans clé. Les noms des clubs passent par le registre.
"""
from __future__ import annotations

import logging
import re
import time
from datetime import datetime
from functools import lru_cache
from html.parser import HTMLParser
from zoneinfo import ZoneInfo

import aiohttp

from homeassistant.helpers.aiohttp_client import async_get_clientsession

from . import registry

_LOGGER = logging.getLogger(__name__)
API = "https://fr.wikipedia.org/w/api.php"
USER_AGENT = "RoyalFootTV2/0.1.0 (https://github.com/Geo26160/Royal-foot-tv)"
PARIS = ZoneInfo("Europe/Paris")
MONTHS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
          "septembre", "octobre", "novembre", "décembre")
_DATE = re.compile(r"\b(\d{1,2})(?:er)?\s+(" + "|".join(MONTHS) + r")\s+(20\d\d)", re.I)
_TIME = re.compile(r"\b([01]?\d|2[0-3])\s*[h:]\s*([0-5]\d)\b")
_VENUE = re.compile(r"^(stade|stadium|parc|complexe|arena|groupama|allianz|roazhon|decathlon|matmut|orange)\b", re.I)
_AFTER = re.compile(r"\s*(diffuseur|spectateurs|arbitr|rapport|\().*$", re.I)
_GENERIC = {"stade", "stade municipal", "stadium", "stadion", "parc", "parc des sports", "complexe",
            "complexe sportif", "arena"}
_SIGLE = re.compile(r"^(?:US|AS|ES|SC|FC|RC|CO|CS|AJ|SO|AC|JS)\s+", re.I)
_CACHE: dict[str, tuple[float, str]] = {}


class _Text(HTMLParser):
    """Texte de la page : une ligne par cellule ou paragraphe, sans les notes."""

    BREAKS = {"br", "p", "div", "tr", "td", "th", "li", "table", "h2", "h3", "h4", "dd", "dt"}
    SKIP = {"sup", "style", "script"}

    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self._skip += 1
        elif tag in self.BREAKS:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in self.SKIP:
            self._skip = max(0, self._skip - 1)
        elif tag in self.BREAKS:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self._skip:
            self.parts.append(data.replace("\n", " "))


def to_text(html: str) -> str:
    parser = _Text()
    parser.feed(html)
    return "".join(parser.parts).replace("\xa0", " ").replace("\u202f", " ")


def is_vague(venue: str) -> bool:
    """« Stade » seul (ou « Stade municipal » sans ville) ne désigne aucun lieu."""
    return registry.plain(venue) in _GENERIC or registry.plain((venue or "").split(",")[0]) == "stade"


def _venue(cells: list[str]) -> str:
    cells = [c for c in cells if c]
    for i, cell in enumerate(cells):
        if not _VENUE.match(cell) or registry.canonical(cell):
            continue
        name = _AFTER.sub("", cell).strip(" ,")
        if is_vague(name):  # nom coupé en deux par la mise en page : on recolle la suite
            for part in cells[i + 1:i + 3]:
                rest = _AFTER.sub("", part).strip(" ,")
                if not rest or _TIME.search(rest) or _DATE.search(rest) or registry.canonical(rest):
                    break
                name = f"{name} {rest}".replace(" ,", ",")
                if not is_vague(name):
                    break
        if not is_vague(name):
            return name
    return ""


def _club(cell: str) -> str:
    """Nom officiel, ou nom simplifié pour un club amateur absent du registre."""
    name = re.sub(r"\(.*?\)", "", cell).strip()
    short = _SIGLE.sub("", name)  # « US Saint-Pierre de Milizac » -> « Saint-Pierre de Milizac »
    return registry.canonical(name) or registry.canonical(short) or registry.plain(short)


@lru_cache(maxsize=2)
def _blocks(text: str) -> list[tuple]:
    """Découpe la page une seule fois : (date, texte, cellules, clubs)."""
    dates = list(_DATE.finditer(text))
    out = []
    for i, found in enumerate(dates):
        end = dates[i + 1].start() if i + 1 < len(dates) else len(text)
        block = text[found.end():min(end, found.end() + 600)]
        cells = [c.strip(" -–—\t") for c in re.split(r"[\n·]", block)]
        out.append((found, block, cells, [_club(c) for c in cells if c]))
    return out


def find(text: str, home: str, away: str) -> tuple[datetime | None, str]:
    """(coup d'envoi ou None, stade ou "") du match home - away."""
    wanted = {_club(home), _club(away)}
    best: tuple[datetime | None, str] = (None, "")
    for found, block, cells, filled in _blocks(text):
        # les deux clubs doivent se suivre (feuille de match), pas figurer dans une liste
        spots = [[i for i, club in enumerate(filled) if club == name] for name in wanted]
        # entre les deux : score, prolongation, tirs au but… mais aucun autre club
        if not any(abs(i - j) <= 8 and not any(registry.canonical(filled[k]) for k in range(min(i, j) + 1, max(i, j)))
                   for i in spots[0] for j in spots[-1]):
            continue
        venue = _venue(cells)
        if not venue and any(_VENUE.match(c) and not registry.canonical(c) for c in cells):
            _LOGGER.warning("Wikipédia : lieu incomplet pour %s - %s : %r", home, away, block[:250])
        date = None
        hour = _TIME.search(block)
        if hour:
            try:
                date = datetime(int(found[3]), MONTHS.index(found[2].lower()) + 1, int(found[1]),
                                int(hour[1]), int(hour[2]), tzinfo=PARIS)
            except ValueError:
                date = None
        # le même match peut apparaître deux fois : on garde l'entrée la plus complète
        if bool(date) + bool(venue) > bool(best[0]) + bool(best[1]):
            best = (date, venue)
    return best


async def season_text(hass, season: int) -> str:
    """Page de la saison en texte, gardée 3 h (15 min après une erreur)."""
    page = f"Coupe_de_France_de_football_{season}-{season + 1}"
    hit = _CACHE.get(page)
    if hit and time.monotonic() - hit[0] < 3 * 3600:
        return hit[1]
    stamp, text = time.monotonic(), hit[1] if hit else ""
    try:
        session = async_get_clientsession(hass)
        async with session.get(
            API, params={"action": "parse", "page": page, "prop": "text", "format": "json",
                         "formatversion": "2", "redirects": "1"},
            headers={"User-Agent": USER_AGENT}, timeout=aiohttp.ClientTimeout(total=20),
        ) as resp:
            resp.raise_for_status()
            data = await resp.json(content_type=None)
        text = to_text(data["parse"]["text"])
    except Exception as err:  # noqa: BLE001
        _LOGGER.warning("Wikipédia indisponible (%s) : %s", page, err)
        stamp -= 3 * 3600 - 900
    _CACHE[page] = (stamp, text)
    return text
