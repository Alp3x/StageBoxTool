"""Artist library: save an act (patch, stage plot positions, notes) once and add it to any later festival."""
from __future__ import annotations

import json
import os
import re

from stagebox.core.event import Act
from stagebox.core.project import atomic_write
from stagebox.version import APP_VERSION

KIND = "stagebox-artist"


def safe_name(name: str) -> str:
    return re.sub(r"[^\w .,'()&+-]", "_", name).strip(" .")[:80] or "Untitled"


def save_artist(folder: str, act: Act) -> str:
    """Write the act to <folder>/<name>.json (replacing an older copy). -> path"""
    os.makedirs(folder, exist_ok=True)
    data = act.to_json()
    data.pop("snapshots", None)
    data.pop("co_done", None)
    for k in ("day", "start", "end", "status"):         # schedule belongs to a festival, not to the artist
        data.pop(k, None)
    path = os.path.join(folder, safe_name(act.name) + ".json")
    atomic_write(path, json.dumps({"format": KIND, "app_version": APP_VERSION, "act": data}, indent=2, ensure_ascii=False))
    return path


def list_artists(folder: str) -> list:
    """[(name, path)] sorted by name."""
    if not os.path.isdir(folder):
        return []
    return sorted(((f[:-5], os.path.join(folder, f)) for f in os.listdir(folder) if f.endswith(".json")),
                  key=lambda x: x[0].lower())


def load_artist(path: str) -> Act:
    """A new Act (fresh id) from a library file. Raises ValueError / OSError on bad files."""
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict) or data.get("format") != KIND or not isinstance(data.get("act"), dict):
        raise ValueError("Not an artist library file")
    raw = dict(data["act"])
    raw.pop("id", None)
    return Act.from_json(raw)
