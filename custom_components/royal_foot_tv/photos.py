"""Portraits de joueurs : uniquement des images libres (Wikimedia Commons + Openverse).

Sources, dans l'ordre :
1. Cache local / mémoire
2. Photos déposées à la main dans /config/www/royal_foot_tv/players/
3. Wikidata P18 (Commons)
4. Image libre de l'article Wikipédia (Commons)
5. Recherche directe sur Commons (nom de fichier)
6. Openverse (licences CC commerciales + modification uniquement)

Aucune image propriétaire n'est jamais utilisée.
"""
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

# ───────────────────────── Photos manquantes (Wikimedia / Openverse) ───────────
# Le joueur est identifié sur Wikidata (footballeur + date de naissance, sinon club),
# puis la photo de sa fiche (propriété P18) est servie par Wikimedia Commons.
_UA = "royal_foot_tv/2.0.8 (https://github.com/Geo26160/Royal-foot-tv)"
_WIKI_HEADERS = {"User-Agent": _UA, "Accept": "application/json"}
WIKIDATA_API = "https://www.wikidata.org/w/api.php"
COMMONS_FILE = "https://commons.wikimedia.org/wiki/Special:FilePath/{file}?width=330"
OPENVERSE_API = "https://api.openverse.org/v1/images/"
_PAUSE: dict[str, float] = {}  # pause après un quota atteint
_FOOTBALLER = "Q937857"
_FOOT_WORDS = frozenset({"football", "footballer", "soccer", "futbol", "futebol", "footballeur", "calcio"})
_CHECKED = "#rft-ok"  # marque les photos Openverse passées par le contrôle strict
_FOOTBALL_CLUB = "Q476028"
_WIKIPEDIAS = ("fr", "en", "es", "pt", "it", "de", "nl")
_MAX_AGE = 42  # au-delà, un homonyme ne peut plus être le joueur cherché
_IMAGE_EXT = frozenset({"jpg", "jpeg", "png", "webp"})  # portraits librement utilisables
# Silhouette libre (CC0 / public domain) — affichée seulement si aucune photo trouvée
# et que le appelant demande explicitement un placeholder (async_find_photo(..., placeholder=True)).
# Par défaut on laisse "" pour que la carte affiche les initiales.
PLACEHOLDER_URL = (
    "https://commons.wikimedia.org/wiki/Special:FilePath/"
    "Person_icon_BLACK-01.svg?width=330"
)
_CLUB_IDS: dict[str, list[str]] = {}
_TRIED_WITH_ID: set[str] = set()  # joueurs déjà cherchés avec nom complet ou date de naissance
_WIKI_CACHE: dict[str, str] = {}
WIKI_REASONS: dict[str, str] = {}  # diagnostic : pourquoi un joueur n’a pas de photo
_WIKI_LOCK = asyncio.Lock()
_WIKI_GAP = 0.6
_last = {"wiki": 0.0, "openverse": 0.0}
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


async def _wikidata(session: aiohttp.ClientSession, params: dict, url: str = WIKIDATA_API, retry: int = 2) -> dict:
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
        # Wikidata / CirrusSearch souvent saturé : on attend et on réessaie
        if retry > 0 and ("busy" in code or "ratelimit" in code or "cirrussearch" in code):
            await asyncio.sleep(4 + (2 - retry) * 3)
            return await _wikidata(session, params, url, retry - 1)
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


def _name_overlap(wanted: set[str], names: list[str]) -> bool:
    """Au moins le nom de famille (dernier mot) + un autre élément en commun."""
    for n in names:
        parts = set(_norm(n).split())
        if not parts:
            continue
        if wanted <= parts:
            return True
        # nom de famille + initiale ou prénom
        if wanted & parts and (wanted & parts) >= {max(wanted, key=len)}:
            return True
    return False


def pick_player(name: str, team: str, birth: str, entities: list[dict], clubs: dict[str, list[str]]) -> dict | None:
    """La seule fiche qui correspond avec certitude, sinon None (mieux vaut pas de photo).

    Matching un peu plus tolérant qu'avant :
    - date de naissance exacte (ou même année + club) suffit souvent ;
    - prêt / ancien club : on accepte aussi les clubs non « current » si la date matche ;
    - nom complet unique + âge plausible reste accepté sans club.
    """
    wanted = set(_norm(name).split())
    try:
        born = date.fromisoformat(birth[:10]) if birth else None
    except ValueError:
        born = None
    matches = []
    for ent in entities:
        if not any(v.get("id") == _FOOTBALLER for v in _values(ent, "P106")):
            continue
        ent_names = _names_of(ent)
        if not any(wanted & set(_norm(n).split()) for n in ent_names):
            continue
        parts = _norm(name).split()
        # « P. Victor » : l'initiale doit coller
        if len(parts) > 1 and len(parts[0]) == 1 and not any(
                n.startswith(parts[0]) and parts[-1] in n.split() for n in map(_norm, ent_names)):
            continue
        dates = _birth_dates(ent)
        # club actuel
        club_now = bool(team) and any(
            _same_club(team, clubs.get(v.get("id"), [])) for v in _values(ent, "P54", current=True)
        )
        # club (même passé) — utile en cas de prêt / transfert récent
        club_any = bool(team) and any(
            _same_club(team, clubs.get(v.get("id"), [])) for v in _values(ent, "P54", current=False)
        )
        if born and dates:
            ok = any(abs((d - born).days) <= 1 for d in dates)  # 1 jour : fuseaux
            # même année + (club actuel OU club passé OU nom complet)
            ok = ok or (
                any(d.year == born.year for d in dates)
                and (
                    club_now
                    or club_any
                    or any(wanted <= set(_norm(n).split()) for n in ent_names)
                )
            )
        else:
            ok = club_now or (club_any and any(wanted <= set(_norm(n).split()) for n in ent_names))
        if ok:
            matches.append((ent, club_now or club_any))
    if not matches and not born:
        only = _only_full_name(name, entities)
        if only:
            return only
    # avec date de naissance : accepter un seul footballeur du bon âge même sans club
    if not matches and born:
        only = _only_full_name(name, entities, born=born)
        if only:
            return only
    if len(matches) > 1:  # doublons : la fiche du club, puis celle qui a une image
        matches = [m for m in matches if m[1]] or matches
    if len(matches) > 1:
        matches = [m for m in matches if _values(m[0], "P18")] or matches
    return matches[0][0] if len(matches) == 1 else None


def _only_full_name(name: str, entities: list[dict], born: date | None = None) -> dict | None:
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
    ent = same[0]
    dates = _birth_dates(ent)
    if born and dates:
        if not any(abs((d - born).days) <= 1 or d.year == born.year for d in dates):
            return None
        return ent
    oldest = date.today().year - _MAX_AGE
    return ent if any(d.year >= oldest for d in dates) or not dates else None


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
        return "fiche trouvée mais aucune image libre (Wikidata, Wikipédia, Openverse)"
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


def _is_portrait_file(file: str) -> bool:
    """JPEG / PNG / WebP uniquement (écarte SVG drapeaux, SVG logos, etc.)."""
    ext = file.rpartition(".")[2].lower()
    return ext in _IMAGE_EXT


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
        if ext.lower() in _IMAGE_EXT and f" {' '.join(words)} " in f" {_norm(stem.replace('_', ' '))} ":
            url = _commons_url(file)
            if await _credit(session, url, file):
                return url
    return ""


async def _openverse_photo(session: aiohttp.ClientSession, name: str, team: str = "") -> str:
    """Dernier recours : photo libre sur Openverse (CC commercial + modification).

    Filtre strict : license_type=commercial,modification → redistribution publique OK.
    On exige que le titre ou les tags contiennent le nom du joueur.
    """
    words = _norm(name).split()
    if len(words) < 2 or len(words[0]) == 1:
        return ""
    query = name
    if team:
        query = f"{name} {team} football"
    else:
        query = f"{name} football"
    data = await _get_secondary(session, "openverse", OPENVERSE_API, {
        "q": query,
        "license_type": "commercial,modification",
        "category": "photograph",
        "page_size": 8,
        "format": "json",
    }, 1.0)

    full_name = f" {' '.join(words)} "
    for hit in data.get("results") or []:
        title = _norm(hit.get("title") or "")
        tags = " ".join(
            _norm(t.get("name") if isinstance(t, dict) else t)
            for t in (hit.get("tags") or []) if isinstance(t, (str, dict))
        )
        creator = (hit.get("creator") or "").strip() or "auteur inconnu"
        license_name = (hit.get("license") or "").strip() or "CC"
        # le nom complet, mots à la suite, doit figurer dans le titre
        if full_name not in f" {title} ":
            continue
        # et le titre ou les tags doivent parler de football ou du club
        text = f"{title} {tags}"
        if not (_FOOT_WORDS & set(text.split()) or (team and _same_club(team, [text]))):
            continue
        url = (hit.get("url") or hit.get("thumbnail") or "").strip()
        if not url or not url.startswith("http"):
            continue
        url = url.partition("#")[0] + _CHECKED
        CREDITS[url] = f"{creator}, {license_name} (Openverse)"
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
            # aussi les clubs passés pour le matching tolérant
            club_ids_any = list(dict.fromkeys(
                v.get("id") for e in entities for v in _values(e, "P54", current=False) if v.get("id")
            ))[:50]
            club_ids = list(dict.fromkeys(club_ids + club_ids_any))[:50]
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
            # P18 peut être PNG / WebP — on accepte tout fichier portrait
            file = images[0]
            if _is_portrait_file(file) or not file.rpartition(".")[2]:
                photo = _commons_url(file)
                await _credit(session, photo, file)
            else:
                # SVG ou autre : on tente quand même via Wikipedia / Commons search
                photo = ""
        if player and not photo:
            photo = await _wikipedia_photo(session, player)
        if player and not photo:
            labels = player.get("labels") or {}
            label = next((labels[k]["value"] for k in ("fr", "en", "mul") if k in labels), wanted)
            photo = await _commons_photo(session, label)
        down = False
        if not photo and len(_norm(wanted).split()) >= 2:
            photo = await _fallback_photo(session, wanted, team)
            down = photo is None
    except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as err:
        _note(key, name, f"erreur Wikidata : {type(err).__name__} {err}", logging.WARNING)
        # Wikidata en panne / saturé : on tente quand même les sources de secours
        photo = await _fallback_photo(session, wanted, team) if len(_norm(wanted).split()) >= 2 else None
        if photo:
            _WIKI_CACHE[key] = photo
            WIKI_REASONS.pop(key, None)
            return photo
        return None
    if down:  # rien n'est mémorisé : le joueur sera recherché à nouveau
        _note(key, name, "source de secours indisponible, nouvel essai plus tard")
        return ""
    _WIKI_CACHE[key] = photo
    if birth or full:
        _TRIED_WITH_ID.add(key)
    if photo:
        WIKI_REASONS.pop(key, None)
    else:
        _note(key, name, explain_refusal(wanted, team, birth, entities, clubs))
    return photo


class _Unavailable(Exception):
    """Source de secours en panne ou quota atteint."""


async def _get_secondary(
    session: aiohttp.ClientSession, kind: str, url: str, params: dict, gap: float
) -> dict:
    if time.monotonic() < _PAUSE.get(kind, 0):
        raise _Unavailable(kind)
    await _throttle(kind, gap)
    try:
        async with session.get(
            url, params=params, headers=_WIKI_HEADERS, timeout=aiohttp.ClientTimeout(total=12)
        ) as resp:
            if resp.status != 200:
                if resp.status == 429:
                    _PAUSE[kind] = time.monotonic() + 600
                raise _Unavailable(f"{kind} {resp.status}")
            return await resp.json(content_type=None)
    except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as err:
        raise _Unavailable(f"{kind} {type(err).__name__}") from None


async def _fallback_photo(session: aiohttp.ClientSession, name: str, team: str) -> str | None:
    """Openverse. None si rien trouvé alors que la source n'a pas répondu."""
    down = False
    for search in (_openverse_photo,):
        try:
            if photo := await search(session, name, team):
                return photo
        except _Unavailable as err:
            _LOGGER.debug("Photo %s : %s", name, err)
            down = True
    return None if down else ""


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
            # JPEG / PNG / WebP : écarte drapeaux SVG et dessins vectoriels
            if _is_portrait_file(file):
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


def _trusted(url: str) -> bool:
    """Faux pour les anciennes photos Openverse, acceptées sans contrôle strict."""
    return url.startswith(("/local/", COMMONS_FILE.partition("{")[0])) or url.endswith(_CHECKED)


def _drop_untrusted(rows: list[dict]) -> None:
    for row in rows:
        if row.get("photo") and not _trusted(row["photo"]):
            row.pop("photo")


def apply_cached_photos(found: dict[str, Any]) -> int:
    """Remet tout de suite les photos déjà connues. Retourne le nombre de photos ajoutées."""
    added = 0
    for rows in (found.get("scorers") or [], found.get("assisters") or []):
        _drop_untrusted(rows)
        for row in rows:
            if not row.get("photo"):
                url = PHOTO_URLS.get(photo_key(row.get("name"), row.get("team", "")))
                if url and _trusted(url):
                    row["photo"] = url
                    added += 1
    return added


async def async_enrich_photos(
    session: aiohttp.ClientSession, found: dict[str, Any], on_progress=None
) -> bool:
    """Complète les photos manquantes (modifie `found`). True si au moins une a été ajoutée.

    Source en ligne : Wikimedia puis Openverse. `on_progress()` est appelée toutes les 3 photos trouvées.
    """
    added = 0
    failures = 0
    for rows in (found.get("scorers") or [], found.get("assisters") or []):
        _drop_untrusted(rows)
        for row in rows:
            if row.get("photo"):
                continue
            photo = await async_find_photo(session, row["name"], row.get("team", ""), row.get("birth", ""),
                                           row.get("full_name", ""))
            if photo is None:
                failures += 1
                if failures >= 8:  # services saturés : on arrête, la carte réessaiera plus tard
                    return added > 0
                await asyncio.sleep(1.5)  # laisse respirer CirrusSearch / Openverse
                continue
            failures = 0
            if photo:
                row["photo"] = photo
                added += 1
                if on_progress and added % 3 == 0:
                    on_progress()
    return added > 0


async def async_find_photo(
    session: aiohttp.ClientSession,
    name: str,
    team: str = "",
    birth: str = "",
    full: str = "",
    *,
    placeholder: bool = False,
) -> str | None:
    """Photo d'un joueur : mémoire, puis Wikimedia / Openverse.

    '' si aucune image libre, None si service en panne.
    Si placeholder=True et aucune photo, renvoie PLACEHOLDER_URL (silhouette libre).
    """
    key = photo_key(name, team)
    if PHOTO_URLS.get(key):
        if _trusted(PHOTO_URLS[key]):
            return PHOTO_URLS[key]
        del PHOTO_URLS[key]
    photo = await _wiki_photo(session, name, team, birth, full)
    if photo:
        PHOTO_URLS[key] = photo
        return photo
    if photo == "" and placeholder:
        return PLACEHOLDER_URL
    return photo


def is_known_without_photo(name: str, team: str = "") -> bool:
    """Vrai si Wikimedia / Openverse a déjà répondu « pas de fiche sûre » pour ce joueur."""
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
