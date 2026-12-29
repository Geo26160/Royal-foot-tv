"""Noms d'équipes (corrections d'affichage) ; le registre des clubs est dans registry.py."""
from __future__ import annotations

import re
import unicodedata

from . import registry

# ─── Corrections de nom : nom reçu (normalisé) -> nom affiché ────────────────
TEAM_NAME_ALIASES: dict[str, str] = {
    "internazionale": "Inter Milan",
    "internazionale milano": "Inter Milan",
    "fc internazionale": "Inter Milan",
    "fc internazionale milano": "Inter Milan",
}


def _norm(value: str) -> str:
    text = unicodedata.normalize("NFD", str(value or "").lower())
    text = text.encode("ascii", "ignore").decode("ascii")
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return re.sub(r"\bst\b", "saint", text).strip()


def display_name(name: str | None) -> str:
    """Nom affiché d'une équipe (ex. « Internazionale » -> « Inter Milan »)."""
    if not name:
        return name or ""
    return TEAM_NAME_ALIASES.get(_norm(name), name)


def level_for(name: str | None) -> str | None:
    """Niveau (L1, L2, L3, N1…) d'un club en Coupe de France, None s'il est inconnu."""
    return registry.level(display_name(name)) if name else None
