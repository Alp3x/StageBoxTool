"""TODO"""
from __future__ import annotations

from PySide6.QtWidgets import QWidget


class Page(QWidget):
    """Refreshes lazily: hidden pages only mark themselves stale."""

    def __init__(self) -> None:
        super().__init__()
        self._stale = True

    def mark_stale(self) -> None:
        self._stale = True
        if self.isVisible():
            self._do_refresh()

    def showEvent(self, e) -> None:
        super().showEvent(e)
        if self._stale:
            self._do_refresh()

    def _do_refresh(self) -> None:
        self._stale = False
        self.refresh()

    def refresh(self) -> None:
        pass
