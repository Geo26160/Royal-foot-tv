"""Coupes d'Europe : stade de CHAQUE match d'après Wikipédia (CC BY-SA 4.0).

Le stade habituel d'un club ne suffit pas : terrain neutre, stade non homologué, travaux.
Les pages anglaises donnent le lieu retenu par l'UEFA, match par match.
"""
from __future__ import annotations

import logging
import re
import time
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from zoneinfo import ZoneInfo

import aiohttp

from homeassistant.helpers.aiohttp_client import async_get_clientsession

from . import registry
from .wikipedia import API, USER_AGENT

_LOGGER = logging.getLogger(__name__)
COMPETITIONS = {"uefa_cl": "Champions_League", "uefa_el": "Europa_League", "uefa_conf": "Conference_League"}
PHASES = ("league_phase", "knockout_phase")
PARIS = ZoneInfo("Europe/Paris")  # les pages donnent l'heure CET/CEST de l'UEFA
MONTHS = ("january", "february", "march", "april", "may", "june", "july", "august",
          "september", "october", "november", "december")
_CACHE: dict[str, tuple[float, list]] = {}
# nom affiché par l'intégration -> nom de Wikipédia en anglais
ENGLISH = {
    "naples": "napoli", "fc barcelone": "barcelona", "come": "como", "as rome": "roma",
    "olympiakos": "olympiacos", "club bruges": "club brugge", "aek athenes": "aek athens",
    "rb salzbourg": "red bull salzburg", "az alkmaar": "az", "nec nijmegen": "nec",
    "ofi crete": "ofi", "fc porto": "porto", "sabah fk": "sabah", "lazio rome": "lazio",
    "seville fc": "sevilla", "valence cf": "valencia", "mayence": "mainz", "fribourg": "freiburg",
    "eintracht francfort": "eintracht frankfurt", "hambourg sv": "hamburger", "bologne": "bologna",
}
_NOISE = {"fc", "fk", "sk", "as", "ac", "cf", "sc", "afc", "tsg", "1899"}
CITIES = {"Bucharest": "Bucarest", "London": "Londres", "Lisbon": "Lisbonne", "Munich": "Munich",
          "Athens": "Athènes", "Seville": "Séville", "Barcelona": "Barcelone", "Geneva": "Genève",
          "Vienna": "Vienne", "Warsaw": "Varsovie", "Brussels": "Bruxelles", "Nicosia": "Nicosie",
          "Yerevan": "Erevan", "Baku": "Bakou", "Belgrade": "Belgrade", "Turin": "Turin"}
NAMES = {"baku olympic stadium": "Stade olympique de Bakou"}


class _Boxes(HTMLParser):
    """Feuilles de match « footballbox » : équipe à domicile, visiteur, lieu."""

    VOID = {"br", "img", "meta", "link", "hr", "input", "wbr", "source", "area", "col"}

    def __init__(self) -> None:
        super().__init__()
        self.boxes: list[dict] = []
        self._stack: list[tuple[str, str | None]] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in self.VOID:
            if tag == "br":
                self.handle_data(" ")
            return
        attrs = dict(attrs)
        classes = (attrs.get("class") or "").split()
        field = None
        if "footballbox" in classes or "vevent" in classes:
            self.boxes.append({"home": "", "away": "", "place": "", "right": "", "left": "", "score": ""})
        elif "fhome" in classes:
            field = "home"
        elif "faway" in classes:
            field = "away"
        elif "fscore" in classes:
            field = "score"
        elif "fleft" in classes:
            field = "left"
        elif attrs.get("itemprop") == "location":
            field = "place"
        elif "fright" in classes:
            field = "right"
        if tag in ("sup", "style", "script"):
            self._skip += 1
        self._stack.append((tag, field))

    def handle_endtag(self, tag):
        for i in range(len(self._stack) - 1, -1, -1):
            if self._stack[i][0] == tag:
                for closed, _ in self._stack[i:]:
                    if closed in ("sup", "style", "script"):
                        self._skip -= 1
                del self._stack[i:]
                return

    def handle_data(self, data):
        if self._skip or not self.boxes:
            return
        field = next((f for _, f in reversed(self._stack) if f), None)
        if field:
            self.boxes[-1][field] += data.replace("\n", " ")


def _kickoff(text: str) -> datetime | None:
    day = re.search(r"(20\d\d)-(\d\d)-(\d\d)", text)
    if day:
        year, month, number = (int(x) for x in day.groups())
    else:
        day = re.search(r"(\d{1,2})\s+(" + "|".join(MONTHS) + r")\s+(20\d\d)", text, re.I)
        if not day:
            return None
        year, month, number = int(day[3]), MONTHS.index(day[2].lower()) + 1, int(day[1])
    hour = re.search(r"\b([01]?\d|2[0-3]):([0-5]\d)\b", text)
    if not hour:
        return None
    try:
        return datetime(year, month, number, int(hour[1]), int(hour[2]), tzinfo=PARIS).astimezone(timezone.utc)
    except ValueError:
        return None


def parse(html: str) -> list[tuple]:
    """Liste (domicile, extérieur, lieu, coup d'envoi, score)."""
    parser = _Boxes()
    parser.feed(html)
    out = []
    for box in parser.boxes:
        place = box["place"] or box["right"].split("Attendance")[0].split("Referee")[0]
        home, away, place = (" ".join(t.split()) for t in (box["home"], box["away"], place))
        if not home or not away:
            continue
        place = "" if place.upper().startswith("TB") else place.strip(" ,")
        score = re.match(r"\s*(\d+)\s*[–-]\s*(\d+)", box["score"])
        out.append((home, away, place, _kickoff(" ".join(box["left"].split())),
                    [int(score[1]), int(score[2])] if score else None))
    return out


def _words(name: str) -> set[str]:
    name = name.replace("'", "").replace("’", "")  # « Be'er » = « Beer »
    key = registry.plain(registry.canonical(name) or name)
    key = ENGLISH.get(key, key)
    words = set(key.split())
    return words - _NOISE or words


def _same(a: set[str], b: set[str]) -> bool:
    return a <= b or b <= a


def _find(boxes: list, home: str, away: str) -> list[tuple]:
    """Feuilles du match home - away (dans cet ordre)."""
    h, a = _words(home), _words(away)
    exact = [x for x in boxes if _words(x[0]) == h and _words(x[1]) == a]
    return exact or [x for x in boxes if _same(_words(x[0]), h) and _same(_words(x[1]), a)]


def venue_for(boxes: list, home: str, away: str) -> str:
    """Lieu du match, ou ""."""
    places = {x[2] for x in _find(boxes, home, away) if x[2]}
    return places.pop() if len(places) == 1 else ""


def match(boxes: list, home: str, away: str) -> tuple[datetime | None, list | None]:
    """(coup d'envoi, score) du match, si une seule feuille correspond."""
    found = _find(boxes, home, away)
    return (found[0][3], found[0][4]) if len(found) == 1 else (None, None)


def stale(events: list[dict], boxes: list) -> bool:
    """La liste Highlightly gardée en mémoire ne suffit plus : résultat ou affiche manquants."""
    now = datetime.now(timezone.utc)
    pairs = []
    for event in events:
        sides = event["competitions"][0]["competitors"]
        pairs.append(tuple(_words(c["team"]["displayName"]) for c in sides))
        kickoff = datetime.fromisoformat(event["date"].replace("Z", "+00:00"))
        if (not event["status"]["type"]["completed"]
                and now - timedelta(days=7) < kickoff < now - timedelta(hours=3)):
            return True
    for home, away, _, kickoff, _ in boxes:  # nouveau tirage au sort
        if kickoff and now < kickoff < now + timedelta(days=14):
            h, a = _words(home), _words(away)
            if not any(_same(h, x) and _same(a, y) for x, y in pairs):
                return True
    return False


def pretty(place: str, usual: str | None) -> str:
    """« Stade, Ville » ; on garde l'écriture de la table quand c'est le même stade."""
    parts = [p.strip() for p in place.split(",") if p.strip()]
    stadium = parts[0]
    if usual:
        generic = {"stade", "stadium", "estadio", "stadio", "estadi", "arena", "de", "the"}
        a = set(registry.plain(stadium).split()) - generic
        b = set(registry.plain(usual.rsplit(",", 1)[0]).split()) - generic
        if a and b and (a <= b or b <= a):
            return usual
    if registry.plain(stadium) == "olympic stadium" and parts[1:2] == ["Baku"]:
        return "Stade olympique de Bakou"
    stadium = NAMES.get(registry.plain(stadium), stadium)
    city = parts[1] if len(parts) > 1 else ""
    city = CITIES.get(city, city)
    return f"{stadium}, {city}" if city and city not in stadium else stadium


async def _page(hass, page: str, required: bool) -> list:
    hit = _CACHE.get(page)
    if hit and time.monotonic() - hit[0] < 3 * 3600:
        return hit[1]
    stamp, boxes = time.monotonic(), hit[1] if hit else []
    try:
        session = async_get_clientsession(hass)
        async with session.get(
            API.replace("//fr.", "//en."),
            params={"action": "parse", "page": page, "prop": "text", "format": "json",
                    "formatversion": "2", "redirects": "1"},
            headers={"User-Agent": USER_AGENT}, timeout=aiohttp.ClientTimeout(total=20),
        ) as resp:
            resp.raise_for_status()
            data = await resp.json(content_type=None)
        boxes = parse(data["parse"]["text"])
        if required and not boxes:
            _LOGGER.warning("Wikipédia : aucune feuille de match lue sur %s", page)
    except Exception as err:  # noqa: BLE001
        (_LOGGER.warning if required else _LOGGER.debug)("Wikipédia indisponible (%s) : %s", page, err)
        stamp -= 3 * 3600 - 900
    _CACHE[page] = (stamp, boxes)
    return boxes


async def boxes(hass, league_id: str, season: int) -> list:
    name = COMPETITIONS.get(league_id)
    if not name:
        return []
    out: list = []
    for phase in PHASES:
        page = f"{season}–{(season + 1) % 100:02d}_UEFA_{name}_{phase}"
        out += await _page(hass, page, phase == "league_phase")
    return out
