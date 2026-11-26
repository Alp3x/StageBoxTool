"""Application log: errors that are shown to the user as a message are also written here with the
full traceback, so problems can be diagnosed later (Help › Open log folder)."""
from __future__ import annotations

import logging
import logging.handlers
import os

log = logging.getLogger("stagebox")


def log_dir() -> str:
    from PySide6.QtCore import QStandardPaths
    d = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation) or os.path.expanduser("~")
    os.makedirs(d, exist_ok=True)
    return d


def setup_logging() -> str:
    """Log to <app data>/stagebox.log (rotated at 1 MB, 3 files kept). Returns the file path."""
    path = os.path.join(log_dir(), "stagebox.log")
    h = logging.handlers.RotatingFileHandler(path, maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    log.addHandler(h)
    log.setLevel(logging.INFO)
    return path
