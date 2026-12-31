"""Portraits de joueurs : uniquement des images libres de Wikimedia Commons."""
from __future__ import annotations

import asyncio
import logging
import re
import time
import unicodedata
import urllib.parse
from datetime import date
from typing import Any

import aiohttp

_LOGGER = logging.getLogger(__name__)
# adresse de la photo -> « auteur, licence » (attribution exigée par les licences CC)
CREDITS: dict[str, str] = {}

# ───────────────────────── Photos manquantes (Wikimedia) ───────────────────────
# Le joueur est identifié sur Wikidata (footballeur + date de naissance, sinon club),
# puis la photo de sa fiche (propriété P18) est servie par Wikimedia Commons.
_UA = "royal_foot_tv/2.0.5 (https://github.com/Geo26160/Royal-foot-tv)"
_WIKI_HEADERS = {"User-Agent": _UA, "Accept": "application/json"}
WIKIDATA_API = "https://www.wikidata.org/w/api.php"
COMMONS_FILE = "https://commons.wikimedia.org/wiki/Special:FilePath/{file}?width=330"
_FOOTBALLER = "Q937857"
_FOOTBALL_CLUB = "Q476028"
_WIKIPEDIAS = ("fr", "en", "es", "pt", "it", "de", "nl")
_MAX_AGE = 42  # au-delà, un homonyme ne peut plus être le joueur cherché
_CLUB_IDS: dict[str, list[str]] = {}
_TRIED_WITH_ID: set[str] = set()  # joueurs déjà cherchés avec nom complet ou date de naissance
_WIKI_CACHE: dict[str, str] = {}
WIKI_REASONS: dict[str, str] = {}  # diagnostic : pourquoi un joueur n’a pas de photo
_WIKI_LOCK = asyncio.Lock()
_WIKI_GAP = 0.6
_last = {"wiki": 0.0}
# Mots trop communs pour distinguer deux clubs
_CLUB_NOISE = frozenset(
    "fc cf sc ac as sk fk afc cs cd ud rc us sv tsg club football futbol foot calcio de la le "
    "sporting real athletic atletico united city olympique stade racing union".split()
)


_PLAIN = str.maketrans("øłđı", "oldi")


def _norm(text: str | None) -> str:
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(c for c in text if not unicodedata.combining(c)).lower()
    text = text.translate(_PLAIN)  # ø, ł, đ… ne sont pas décomposés par NFKD
    return " ".join("".join(c if c.isalnum() else " " for c in text).split())


def photo_key(name: str, team: str = "") -> str:
    """Clé de mémoire : le club sépare les homonymes."""
    return f"{_norm(name)}|{_norm(team)}"


async def _throttle(kind: str, gap: float) -> None:
    wait = gap - (time.monotonic() - _last[kind])
    if wait > 0:
        await asyncio.sleep(wait)
    _last[kind] = time.monotonic()


async def _wikidata(session: aiohttp.ClientSession, params: dict, url: str = WIKIDATA_API, retry: bool = True) -> dict:
    async with _WIKI_LOCK:
        await _throttle("wiki", _WIKI_GAP)
        async with session.get(
            url,
            params={**params, "format": "json"},
            headers=_WIKI_HEADERS,
            timeout=aiohttp.ClientTimeout(total=12),
        ) as resp:
            resp.raise_for_status()
            data = await resp.json(content_type=None)
    if "error" in data:
        code = str(data["error"].get("code", "erreur Wikidata"))
        if retry and ("busy" in code or "ratelimit" in code):
            await asyncio.sleep(5)
            return await _wikidata(session, params, url, False)
        raise ValueError(code)
    return data


def _values(entity: dict, prop: str, current: bool = False) -> list:
    """Valeurs d'une propriété ; `current` écarte celles qui ont une date de fin (ancien club)."""
    out = []
    for claim in (entity.get("claims") or {}).get(prop) or []:
        if claim.get("rank") == "deprecated" or (current and "P582" in (claim.get("qualifiers") or {})):
            continue
        value = ((claim.get("mainsnak") or {}).get("datavalue") or {}).get("value")
        if value is not None:
            out.append(value)
    return out


def _names_of(entity: dict) -> list[str]:
    names = [v.get("value", "") for v in (entity.get("labels") or {}).values()]
    for aliases in (entity.get("aliases") or {}).values():
        names += [v.get("value", "") for v in aliases]
    return names


def _birth_dates(entity: dict) -> list[date]:
    out = []
    for value in _values(entity, "P569"):
        try:
            if value.get("precision", 0) >= 11:  # au jour près
                out.append(date.fromisoformat(value["time"][1:11]))
        except (KeyError, ValueError, AttributeError):
            continue
    return out


def _same_club(team: str, club_names: list[str]) -> bool:
    wanted = set(_norm(team).split()) - _CLUB_NOISE
    if not wanted:  # « Union », « Sporting » seuls : on exige le nom complet
        return any(_norm(team) == _norm(n) for n in club_names)
    return any(wanted <= set(_norm(n).split()) for n in club_names)


def pick_player(name: str, team: str, birth: str, entities: list[dict], clubs: dict[str, list[str]]) -> dict | None:
    """La seule fiche qui correspond avec certitude, sinon None (mieux vaut pas de photo)."""
    wanted = set(_norm(name).split())
    try:
        born = date.fromisoformat(birth[:10]) if birth else None
    except ValueError:
        born = None
    matches = []
    for ent in entities:
        if not any(v.get("id") == _FOOTBALLER for v in _values(ent, "P106")):
            continue
        if not any(wanted & set(_norm(n).split()) for n in _names_of(ent)):
            continue
        parts = _norm(name).split()
        if len(parts) > 1 and len(parts[0]) == 1 and not any(
                n.startswith(parts[0]) and parts[-1] in n.split() for n in map(_norm, _names_of(ent))):
            continue
        dates = _birth_dates(ent)
        club = bool(team) and any(
            _same_club(team, clubs.get(v.get("id"), [])) for v in _values(ent, "P54", current=True)
        )
        if born and dates:
            ok = any(abs((d - born).days) <= 1 for d in dates)  # 1 jour : fuseaux horaires
            # date saisie différemment : nom complet + club + même année suffisent
            ok = ok or (
                club
                and any(d.year == born.year for d in dates)
                and any(wanted <= set(_norm(n).split()) for n in _names_of(ent))
            )
        else:
            ok = club
        if ok:
            matches.append((ent, club))
    if not matches and not born:
        only = _only_full_name(name, entities)
        if only:
            return only
    if len(matches) > 1:  # doublons : la fiche du club actuel, puis celle qui a une image
        matches = [m for m in matches if m[1]] or matches
    if len(matches) > 1:
        matches = [m for m in matches if _values(m[0], "P18")] or matches
    return matches[0][0] if len(matches) == 1 else None


def _only_full_name(name: str, entities: list[dict]) -> dict | None:
    """Nom complet porté par un seul footballeur en âge de jouer (club Wikidata absent ou périmé)."""
    full = _norm(name)
    parts = full.split()
    if len(parts) < 2 or len(parts[0]) == 1:
        return None
    same = [
        e for e in entities
        if any(v.get("id") == _FOOTBALLER for v in _values(e, "P106"))
        and any(_norm(n) == full for n in _names_of(e))
    ]
    if len(same) != 1:
        return None
    oldest = date.today().year - _MAX_AGE
    return same[0] if any(d.year >= oldest for d in _birth_dates(same[0])) else None


async def _club_ids(session: aiohttp.ClientSession, team: str) -> list[str]:
    """Identifiants Wikidata des clubs de football portant ce nom (gardés en mémoire)."""
    key = _norm(team)
    if key not in _CLUB_IDS:
        found = await _wikidata(session, {
            "action": "query", "list": "search", "srlimit": 3,
            "srsearch": f"{key} haswbstatement:P31={_FOOTBALL_CLUB}",
        })
        _CLUB_IDS[key] = [h["title"] for h in (found.get("query") or {}).get("search") or []]
    return _CLUB_IDS[key]


def explain_refusal(name: str, team: str, birth: str, entities: list[dict], clubs: dict[str, list[str]]) -> str:
    """Résumé lisible des candidats écartés."""
    if not entities:
        return "aucun résultat de recherche"
    if pick_player(name, team, birth, entities, clubs):
        return "fiche trouvée mais aucune image libre (Wikidata, Wikipédia)"
    seen = []
    for ent in entities[:5]:
        label = (_names_of(ent) or ["?"])[0]
        job = any(v.get("id") == _FOOTBALLER for v in _values(ent, "P106"))
        dates = ",".join(d.isoformat() for d in _birth_dates(ent)) or "?"
        current = [(clubs.get(v.get("id")) or [v.get("id")])[0] for v in _values(ent, "P54", current=True)]
        seen.append(f"{label} [footballeur={job}, né={dates}, clubs={'/'.join(map(str, current[-3:]))}]")
    return f"refusé (joueur : né={birth or '?'}, club={team or '?'}) ; candidats : " + " ; ".join(seen)


def _note(key: str, name: str, reason: str, level: int = logging.DEBUG) -> None:
    WIKI_REASONS[key] = reason
    _LOGGER.log(level, "Photo %s : %s", name, reason)


def identify(name: str, squad: list[dict]) -> dict | None:
    """Le joueur d'un effectif désigné par ce nom (« P. Victor » ou nom complet), s'il est seul."""
    words = _norm(name).split()
    if not words:
        return None
    same = [p for p in squad if _norm(p.get("name") or "") == " ".join(words)]
    if not same and len(words) > 1 and len(words[0]) == 1:
        rest = set(words[1:])
        same = [p for p in squad
                if (n := _norm(p.get("name") or "")).startswith(words[0]) and rest <= set(n.split()[1:])]
    return same[0] if len(same) == 1 else None


async def _commons_photo(session: aiohttp.ClientSession, name: str) -> str:
    """Photo de Commons dont le nom de fichier contient le nom complet du joueur ; '' sinon."""
    words = _norm(name).split()
    if len(words) < 2 or len(words[0]) == 1:
        return ""
    data = await _wikidata(session, {
        "action": "query", "list": "search", "srnamespace": 6, "srlimit": 10,
        "srsearch": f'"{name}"',
    }, "https://commons.wikimedia.org/w/api.php")
    for hit in (data.get("query") or {}).get("search") or []:
        file = (hit.get("title") or "").partition(":")[2]
        stem, _, ext = file.rpartition(".")
        if ext.lower() in ("jpg", "jpeg") and f" {' '.join(words)} " in f" {_norm(stem.replace('_', ' '))} ":
            url = _commons_url(file)
            if await _credit(session, url, file):
                return url
    return ""


async def _wiki_photo(
    session: aiohttp.ClientSession, name: str, team: str = "", birth: str = "", full: str = ""
) -> str | None:
    """Adresse de la photo, '' si aucune fiche sûre, None si le service est en erreur."""
    key = photo_key(name, team)
    if key in _WIKI_CACHE and (_WIKI_CACHE[key] or not (birth or full) or key in _TRIED_WITH_ID):
        return _WIKI_CACHE[key]
    wanted = full or name
    try:
        photo = ""
        entities, clubs, player = [], {}, None
        words = _norm(wanted).split()
        queries = [" ".join(words)]
        if len(words) > 1 and len(words[0]) == 1:
            queries = [words[-1]]
        elif birth and len(words) > 1:  # prénom écrit autrement : la date de naissance départage
            queries.append(words[-1])
        searches = [(query, False) for query in queries]
        if team and words:  # dernier recours : ce nom de famille parmi les joueurs du club
            searches.append((words[-1], True))
        for query, by_club in searches:
            search = f"{query} haswbstatement:P106={_FOOTBALLER}"
            if by_club:
                clubs_wanted = await _club_ids(session, team)
                if not clubs_wanted:
                    continue
                search += " haswbstatement:" + "|".join(f"P54={c}" for c in clubs_wanted)
            found = await _wikidata(session, {
                "action": "query", "list": "search", "srlimit": 10, "srsearch": search,
            })
            ids = [h["title"] for h in (found.get("query") or {}).get("search") or []]
            if not ids:
                continue
            data = await _wikidata(session, {
                "action": "wbgetentities", "ids": "|".join(ids),
                "props": "claims|labels|aliases|sitelinks", "languages": "fr|en|mul",
            })
            entities = list((data.get("entities") or {}).values())
            club_ids = list(dict.fromkeys(
                v.get("id") for e in entities for v in _values(e, "P54", current=True) if v.get("id")
            ))[:50]
            if club_ids:
                data = await _wikidata(session, {
                    "action": "wbgetentities", "ids": "|".join(club_ids),
                    "props": "labels|aliases", "languages": "fr|en|mul",
                })
                clubs = {k: _names_of(v) for k, v in (data.get("entities") or {}).items()}
            player = pick_player(wanted, team, birth, entities, clubs)
            if player:
                break
        images = _values(player, "P18") if player else []
        if images:
            photo = _commons_url(images[0])
            await _credit(session, photo, images[0])
        elif player:
            photo = await _wikipedia_photo(session, player)
        if player and not photo:
            labels = player.get("labels") or {}
            label = next((labels[k]["value"] for k in ("fr", "en", "mul") if k in labels), wanted)
            photo = await _commons_photo(session, label)
    except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as err:
        _note(key, name, f"erreur Wikidata : {type(err).__name__} {err}", logging.WARNING)
        return None
    _WIKI_CACHE[key] = photo
    if birth or full:
        _TRIED_WITH_ID.add(key)
    if photo:
        WIKI_REASONS.pop(key, None)
    else:
        _note(key, name, explain_refusal(wanted, team, birth, entities, clubs))
    return photo


def _commons_url(file: str) -> str:
    return COMMONS_FILE.format(file=urllib.parse.quote(file.replace(" ", "_"), safe=""))


async def _wikipedia_photo(session: aiohttp.ClientSession, player: dict) -> str:
    """Image principale libre d'un article Wikipédia du joueur, présente sur Commons ; '' sinon."""
    sitelinks = player.get("sitelinks") or {}
    for lang in _WIKIPEDIAS:
        title = (sitelinks.get(f"{lang}wiki") or {}).get("title")
        if not title:
            continue
        data = await _wikidata(session, {
            "action": "query", "prop": "pageimages", "piprop": "name",
            "pilicense": "free", "formatversion": 2, "titles": title,
        }, f"https://{lang}.wikipedia.org/w/api.php")
        for page in (data.get("query") or {}).get("pages") or []:
            file = page.get("pageimage") or ""
            # JPEG seulement : écarte drapeaux, écussons et dessins
            if file.lower().endswith((".jpg", ".jpeg")):
                url = _commons_url(file)
                if await _credit(session, url, file):
                    return url
    return ""


# Photos trouvées (nom normalisé -> adresse), conservées entre deux redémarrages par le coordinateur.
PHOTO_URLS: dict[str, str] = {}


def local_photo_map(directory: str) -> dict[str, str]:
    """Photos déposées à la main dans /config/www/royal_foot_tv/players/ (nom du fichier = nom du joueur)."""
    import os

    out: dict[str, str] = {}
    try:
        for fn in sorted(os.listdir(directory)):
            stem, ext = os.path.splitext(fn)
            if ext.lower() in (".png", ".jpg", ".jpeg", ".webp"):
                out[_norm(stem.replace("-", " ").replace("_", " "))] = f"/local/royal_foot_tv/players/{urllib.parse.quote(fn)}"
    except OSError:
        pass
    return out


def apply_local_photos(found: dict[str, Any], local: dict[str, str]) -> int:
    """Les photos déposées à la main passent avant toutes les autres."""
    n = 0
    if not local:
        return n
    for rows in (found.get("scorers") or [], found.get("assisters") or []):
        for row in rows:
            url = local.get(_norm(row.get("name")))
            if url and row.get("photo") != url:
                row["photo"] = url
                n += 1
    return n


def apply_cached_photos(found: dict[str, Any]) -> int:
    """Remet tout de suite les photos déjà connues. Retourne le nombre de photos ajoutées."""
    added = 0
    for rows in (found.get("scorers") or [], found.get("assisters") or []):
        for row in rows:
            if not row.get("photo"):
                url = PHOTO_URLS.get(photo_key(row.get("name"), row.get("team", "")))
                if url:
                    row["photo"] = url
                    added += 1
    return added


async def async_enrich_photos(
    session: aiohttp.ClientSession, found: dict[str, Any], on_progress=None
) -> bool:
    """Complète les photos manquantes (modifie `found`). True si au moins une a été ajoutée.

    Source en ligne unique : Wikimedia. `on_progress()` est appelée toutes les 3 photos trouvées.
    """
    added = 0
    failures = 0
    for rows in (found.get("scorers") or [], found.get("assisters") or []):
        for row in rows:
            if row.get("photo"):
                continue
            photo = await async_find_photo(session, row["name"], row.get("team", ""), row.get("birth", ""),
                                           row.get("full_name", ""))
            if photo is None:
                failures += 1
                if failures >= 3:  # service en panne ou quota : on réessaiera plus tard
                    return added > 0
                continue
            failures = 0
            if photo:
                row["photo"] = photo
                added += 1
                if on_progress and added % 3 == 0:
                    on_progress()
    return added > 0


async def async_find_photo(
    session: aiohttp.ClientSession, name: str, team: str = "", birth: str = "", full: str = ""
) -> str | None:
    """Photo d'un joueur : mémoire, puis Wikimedia. '' si aucune, None si en panne."""
    key = photo_key(name, team)
    if PHOTO_URLS.get(key):
        return PHOTO_URLS[key]
    photo = await _wiki_photo(session, name, team, birth, full)
    if photo:
        PHOTO_URLS[key] = photo
    return photo


def is_known_without_photo(name: str, team: str = "") -> bool:
    """Vrai si Wikimedia a déjà répondu « pas de fiche sûre » pour ce joueur."""
    return _WIKI_CACHE.get(photo_key(name, team)) == ""


async def _credit(session: aiohttp.ClientSession, url: str, file: str) -> bool:
    """Mémorise l'auteur et la licence. False si le fichier n'est pas sur Commons."""
    data = await _wikidata(session, {
        "action": "query", "prop": "imageinfo", "iiprop": "extmetadata",
        "formatversion": 2, "titles": f"File:{file}",
    }, "https://commons.wikimedia.org/w/api.php")
    for page in (data.get("query") or {}).get("pages") or []:
        if not page.get("imageinfo"):
            continue
        meta = page["imageinfo"][0].get("extmetadata") or {}
        text = lambda k: re.sub(r"<[^>]+>", "", str((meta.get(k) or {}).get("value", ""))).strip()
        CREDITS[url] = f"{text('Artist') or 'auteur inconnu'}, {text('LicenseShortName') or 'licence sur Commons'}"
        return True
    return False
