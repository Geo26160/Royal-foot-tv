"""Écussons : initiales dessinées localement, ou images déposées par l'utilisateur.

Aucun logo de club n'est fourni ni téléchargé par l'intégration.
"""
from __future__ import annotations

import hashlib
import logging
import os
import re
import unicodedata
import urllib.parse

from .registry import canonical

_LOGGER = logging.getLogger(__name__)
_DATA = "royal_foot_tv_2_logos"


def crest(name: str) -> str:
    """Écusson dessiné localement : initiales sur une couleur propre au club."""
    words = [w for w in name.replace("-", " ").split() if w.lower() not in ("fc", "de", "le", "la", "as")] or [name]
    text = (words[0][0] + words[1][0]) if len(words) > 1 else words[0][:3]
    hue = int(hashlib.md5(name.encode()).hexdigest()[:4], 16) % 360
    svg = (f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 40 40'>"
           f"<path d='M4 4h32v20q0 10-16 14Q4 34 4 24z' fill='hsl({hue},55%,35%)'/>"
           f"<text x='20' y='24' font-family='sans-serif' font-size='12' font-weight='700' "
           f"fill='white' text-anchor='middle'>{text.upper()}</text></svg>")
    return "data:image/svg+xml," + urllib.parse.quote(svg)


def file_key(name: str) -> str:
    """« Saint-Étienne » -> « saint-etienne »."""
    text = unicodedata.normalize("NFD", (name or "").lower()).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")


# mots qui n'aident pas à reconnaître un club
_NOISE = {"fc", "afc", "cf", "sc", "sk", "fk", "ac", "as", "rc", "club", "football", "logo", "logos",
          "footylogos", "crest", "badge", "png", "svg"}


def match_key(name: str) -> str:
    """Clé de rapprochement entre un nom de fichier et un nom de club, quelle que soit l'écriture."""
    text = re.sub(r"\([^)]*\)", " ", name or "").translate(str.maketrans("øØłŁđĐ", "oOlLdD"))
    words = [w for w in file_key(text).split("-")
             if w not in ("logo", "logos", "footylogos") and not re.fullmatch(r"(18|19|20)\d\d", w)]
    plain = " ".join(words)
    trimmed = " ".join(w for w in words if w not in _NOISE) or plain
    known = canonical(plain) or canonical(trimmed)
    if known:
        trimmed = " ".join(w for w in file_key(known).split("-") if w not in _NOISE)
    return trimmed


def find_local(local: dict[str, str], name: str) -> str | None:
    """Logo personnel : correspondance exacte, sinon nom partiel s'il n'y a aucune ambiguïté."""
    key = match_key(name)
    if key in local:
        return local[key]
    wanted = set(key.split())
    near = [url for other, url in local.items()
            if min(len(wanted), len(other.split())) >= 2
            and (wanted <= set(other.split()) or set(other.split()) <= wanted)]
    return near[0] if len(near) == 1 else None


def _scan(folder: str) -> dict[str, str]:
    """Logos personnels déposés dans /config/www (jamais dans le dépôt)."""
    os.makedirs(folder, exist_ok=True)
    out = {}
    for entry in os.scandir(folder):
        stem, ext = os.path.splitext(entry.name)
        if ext.lower() in (".png", ".svg", ".webp", ".jpg", ".jpeg"):
            out[match_key(stem)] = (f"/local/royal_foot_tv_2/logos/{urllib.parse.quote(entry.name)}"
                                   f"?v={int(entry.stat().st_mtime)}")
    return out


def _logo(local: dict[str, str], name: str) -> str:
    """Image personnelle si elle existe, sinon initiales.

    Le fragment « #n=…&h=… » permet aux cartes de redessiner les initiales à la demande.
    """
    url = find_local(local, name)
    if not url:
        return crest(name)
    hue = int(hashlib.md5(name.encode()).hexdigest()[:4], 16) % 360
    return f"{url}#n={urllib.parse.quote(name)}&h={hue}"


def with_current(hass, rows: list[dict]) -> list[dict]:
    local = hass.data.get(_DATA, {})
    return [{**r, "team_logo": _logo(local, r.get("team") or "?")} for r in rows]


async def apply(hass, teams: list[dict]) -> None:
    """Pose un écusson sur chaque équipe."""
    try:
        hass.data[_DATA] = await hass.async_add_executor_job(
            _scan, hass.config.path("www", "royal_foot_tv_2", "logos"))
    except OSError as err:
        _LOGGER.warning("Dossier des logos illisible : %s", err)
    local = hass.data.get(_DATA, {})
    for team in teams:
        team["logo"] = _logo(local, team.get("displayName") or "?")
