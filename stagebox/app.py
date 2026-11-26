"""Application entry point."""
from __future__ import annotations

import os
import sys

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

from stagebox.logs import setup_logging
from stagebox.ui import i18n
from stagebox.ui.main_window import MainWindow
from stagebox.ui.theme import (
    DEFAULT_FONT_SCALE,
    DEFAULT_THEME,
    FONT_SCALES,
    apply_theme,
    load_custom_theme,
    resolve_theme,
    theme_name,
)
from stagebox.version import APP_NAME, ORG_NAME


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName(ORG_NAME)
    app.setStyle("Fusion")
    setup_logging()
    settings = QSettings(ORG_NAME, APP_NAME)
    if str(settings.value("ui_style", "")) != "minimal":          # one-time move to the new default look
        old = resolve_theme(theme_name(str(settings.value("theme", DEFAULT_THEME))), None)
        settings.setValue("theme", "Minimal Light" if old.get("mode") == "light" else "Minimal Dark")
        settings.setValue("ui_style", "minimal")
    theme = theme_name(str(settings.value("theme", DEFAULT_THEME)))
    custom = load_custom_theme(settings)
    scale = str(settings.value("font_scale", DEFAULT_FONT_SCALE))
    apply_theme(app, theme, custom, FONT_SCALES.get(scale, FONT_SCALES[DEFAULT_FONT_SCALE]))
    i18n.install(app, str(settings.value("language", "en")))
    win = MainWindow()
    win.show()
    if len(sys.argv) > 1 and os.path.isfile(sys.argv[1]):
        win.open_path(sys.argv[1], ask=False)
    return app.exec()
