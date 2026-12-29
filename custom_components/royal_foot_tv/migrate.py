"""Reprise des données de Royal Foot TV 2 (statistiques, caches, logos, photos)."""
from __future__ import annotations

import json
import shutil
from pathlib import Path

OLD = "royal_foot_tv_2"
NEW = "royal_foot_tv"


def import_v2(config_dir: str) -> None:
    """Copie sans rien écraser ni supprimer les données de la version 2."""
    storage = Path(config_dir, ".storage")
    for source in [*storage.glob(f"{OLD}.*"), *storage.glob(f"{OLD}_player_photos*")]:
        target = storage / source.name.replace(OLD, NEW, 1)
        if target.exists():
            continue
        data = json.loads(source.read_text(encoding="utf-8"))
        data["key"] = target.name
        temp = target.with_name(target.name + ".tmp")
        temp.write_text(json.dumps(data), encoding="utf-8")
        temp.replace(target)
    for name in ("logos", "players"):
        source = Path(config_dir, "www", OLD, name)
        if not source.is_dir():
            continue
        target = Path(config_dir, "www", NEW, name)
        target.mkdir(parents=True, exist_ok=True)
        for item in source.iterdir():
            if item.is_file() and not (target / item.name).exists():
                shutil.copy2(item, target / item.name)
