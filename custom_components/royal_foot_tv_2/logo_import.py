"""Import de logos personnels (image ou zip) vers /config/www/royal_foot_tv_2/logos."""
from __future__ import annotations

import json
import os
import re
import zipfile
from pathlib import Path

from .logos import file_key
from .sources import club
from .registry import canonical

EXTENSIONS = (".png", ".jpg", ".jpeg", ".svg", ".webp")
MAX_SIZE = 2 * 1024 * 1024
MAX_FILES = 600
# Numéros Football Manager des packs (fichiers « TCM1_865.png ») -> club
FM_IDS = {
    824: "Auxerre", 826: "Monaco", 827: "Nancy", 828: "Saint-Étienne", 839: "Dijon", 840: "Guingamp",
    844: "Metz", 846: "Nantes", 852: "Grenoble", 856: "Le Havre", 857: "Le Mans", 858: "Lille",
    859: "Montpellier", 862: "Nice", 865: "Lyon", 866: "Marseille", 867: "Paris FC",
    868: "Paris Saint-Germain", 871: "Lens", 872: "Strasbourg", 873: "Red Star", 875: "Angers",
    884: "Rennes", 886: "Toulouse", 1966: "Annecy", 1971: "Troyes", 1992: "Clermont",
    1999: "Marseille Endoume", 2005: "Lorient", 2009: "Sochaux", 2047: "Reims", 2048: "Rodez",
    2061: "Brest", 2062: "Laval", 2072: "Dunkerque", 2090: "Pau",
    600: "Bournemouth", 602: "Arsenal", 603: "Aston Villa", 617: "Brentford", 618: "Brighton",
    630: "Chelsea", 639: "Coventry City", 642: "Crystal Palace", 650: "Everton", 654: "Fulham",
    665: "Hull City", 667: "Ipswich Town", 671: "Leeds United", 676: "Liverpool",
    679: "Manchester City", 680: "Manchester United", 688: "Newcastle United",
    692: "Nottingham Forest", 722: "Sunderland", 728: "Tottenham", 735: "West Ham", 740: "Wolverhampton",
    901: "Bayer Leverkusen", 907: "Borussia Dortmund", 915: "Bayern Munich", 944: "Fribourg",
    960: "VfB Stuttgart", 879226: "1899 Hoffenheim",
    1687: "Atlético Madrid", 1708: "FC Barcelone", 1710: "Getafe", 1724: "Celta Vigo",
    1733: "Real Betis", 1736: "Real Madrid", 1742: "Real Sociedad", 1777: "Villarreal",
    1099: "AC Milan", 1100: "AS Rome", 1106: "Atalanta Bergame", 1123: "Côme", 1135: "Inter Milan",
    1139: "Juventus", 1150: "Naples",
    1866: "Besiktas", 1870: "Fenerbahçe", 1871: "Galatasaray", 1879: "Trabzonspor",
    1478: "FC Porto", 1487: "Benfica", 1488: "Braga", 1489: "Sporting CP",
    168: "La Gantoise", 186: "Club Bruges", 256: "Anderlecht", 278: "Saint-Trond",
    288: "Union Saint-Gilloise", 482: "Aarhus GF", 505: "FC Copenhague", 526: "Midtjylland",
    825: "Cannes", 860: "Nimes", 881: "Epinal", 888: "Valenciennes", 1975: "Racing Besançon",
    1980: "Bourg-en-bresse 01", 1987: "Châteaubriant", 2002: "Boulogne", 2075: "Orléans",
    2083: "Versailles", 914571: "Reipertswiller", 3500294: "Lannion",
    3501956: "Concarneau", 8162194: "Anglet Genets", 8430419: "Bayonne", 8431056: "Castanet",
}

# Suffixes techniques fréquemment ajoutés par les sites de logos.
# La résolution par alias ci-dessous couvre aussi les suffixes inconnus séparés par un tiret.
_TECHNICAL_SUFFIXES = {
    "logo", "logos", "badge", "badges", "crest", "crests", "emblem", "emblems",
    "image", "images", "imagetel", "telocimg", "footylogos", "png", "jpg", "jpeg",
    "svg", "webp", "fc", "official",
}


def _known_club(raw: str) -> str | None:
    """Retourne le nom canonique seulement si le nom est reconnu."""
    if not raw:
        return None
    known = canonical(raw)
    return club(known)["displayName"] if known else None


def _strip_filename_suffix(stem: str) -> str:
    """Retire les suffixes techniques explicites, sans toucher au nom du club."""
    parts = re.split(r"[-_\s]+", stem.strip())
    while len(parts) > 1 and parts[-1].lower() in _TECHNICAL_SUFFIXES:
        parts.pop()
    return " ".join(parts)


def club_of(filename: str, manifest_name: str | None = None) -> str | None:
    """Déduit le club depuis le manifeste ou le nom du fichier."""
    if manifest_name:
        # Les packs ajoutent parfois une traduction ou un sigle entre parenthèses.
        clean = re.sub(r"\s*\([^)]*\)\s*$", "", manifest_name).strip()
        if clean:
            return club(clean)["displayName"]

    stem = os.path.splitext(os.path.basename(filename))[0]
    numbered = re.fullmatch(r"(?:TCM\d*_)?(\d+)", stem, re.IGNORECASE)
    if numbered:
        return FM_IDS.get(int(numbered.group(1)))

    candidate = _strip_filename_suffix(stem)
    known = _known_club(candidate)
    if known:
        return known

    # Repli prudent : retire progressivement les derniers blocs (y compris les
    # suffixes propriétaires inconnus) uniquement si le préfixe devient un alias connu.
    parts = re.split(r"[-_\s]+", stem.strip())
    while len(parts) > 1:
        parts.pop()
        known = _known_club(" ".join(parts))
        if known:
            return known

    # Compatibilité historique : les noms simples non présents dans la table
    # restent importables avec le même mécanisme qu'avant.
    return club(stem.replace("-", " ").replace("_", " "))["displayName"] if stem else None


def _manifest_names(archive: zipfile.ZipFile) -> dict[str, str]:
    """Lit facultativement included-logos.json (nom de fichier -> nom de club)."""
    try:
        info = next(
            item for item in archive.infolist()
            if os.path.basename(item.filename).lower() == "included-logos.json"
        )
        if info.file_size > 512 * 1024:
            return {}
        entries = json.loads(archive.read(info).decode("utf-8-sig"))
    except (StopIteration, OSError, UnicodeError, json.JSONDecodeError):
        return {}
    if not isinstance(entries, list):
        return {}
    result = {}
    for entry in entries:
        if isinstance(entry, dict) and entry.get("filename") and entry.get("name"):
            result[os.path.basename(str(entry["filename"])).casefold()] = str(entry["name"])
    return result


# Le même club porte parfois un autre nom selon la compétition
ALIASES = {"paris-saint-germain": ["PSG"], "psg": ["Paris Saint-Germain"], "troyes": ["Estac Troyes"]}


def _write(folder: str, name: str, ext: str, data: bytes) -> None:
    for other in ALIASES.get(file_key(name), []):
        _write_one(folder, other, ext, data)
    _write_one(folder, name, ext, data)


def _write_one(folder: str, name: str, ext: str, data: bytes) -> None:
    key = file_key(name)
    for old in EXTENSIONS:  # un seul fichier par club
        Path(folder, key + old).unlink(missing_ok=True)
    Path(folder, key + ext).write_bytes(data)


def import_file(path: Path, folder: str, chosen: str = "") -> int:
    """Renvoie le nombre de logos rangés."""
    os.makedirs(folder, exist_ok=True)
    count = 0
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as archive:
            manifest = _manifest_names(archive)
            for info in archive.infolist():
                ext = os.path.splitext(info.filename)[1].lower()
                if (info.is_dir() or "__MACOSX" in info.filename or ext not in EXTENSIONS
                        or info.file_size > MAX_SIZE or count >= MAX_FILES):
                    continue
                manifest_name = manifest.get(os.path.basename(info.filename).casefold())
                name = club_of(info.filename, manifest_name)
                if name:
                    _write(folder, name, ext, archive.read(info))
                    count += 1
        return count
    ext = path.suffix.lower()
    name = chosen or club_of(path.name)
    if name and ext in EXTENSIONS and path.stat().st_size <= MAX_SIZE:
        _write(folder, name, ext, path.read_bytes())
        count = 1
    return count
