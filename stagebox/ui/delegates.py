"""Item delegates for the channel tables."""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QAbstractItemDelegate,
    QComboBox,
    QCompleter,
    QLineEdit,
    QStyledItemDelegate,
)


class PaddedDelegate(QStyledItemDelegate):
    """Adds a little left padding to displayed text."""

    def initStyleOption(self, option, index) -> None:
        super().initStyleOption(option, index)
        if option.text:
            option.text = "  " + option.text


class TextDelegate(PaddedDelegate):
    def __init__(self, parent, suggest=None) -> None:
        super().__init__(parent)
        self.suggest = suggest

    def createEditor(self, parent, option, index):
        e = QLineEdit(parent)
        e.setFrame(False)
        if self.suggest:
            c = QCompleter(self.suggest(index), e)
            c.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
            c.setFilterMode(Qt.MatchFlag.MatchContains)
            e.setCompleter(c)
        return e

    def setEditorData(self, editor, index) -> None:
        editor.setText(str(index.data(Qt.ItemDataRole.EditRole) or ""))
        editor.selectAll()

    def setModelData(self, editor, model, index) -> None:
        model.setData(index, editor.text().strip())


class ComboDelegate(PaddedDelegate):
    """Drop-down that opens instantly and commits on selection."""

    def __init__(self, parent, options) -> None:
        super().__init__(parent)
        self.options = options                      # options(index) -> [(label, value)]

    def createEditor(self, parent, option, index):
        cb = QComboBox(parent)
        for label, value in self.options(index):
            cb.addItem(label, value)
        cb.activated.connect(lambda _i, e=cb: self._finish(e))
        QTimer.singleShot(0, cb.showPopup)
        return cb

    def _finish(self, editor) -> None:
        self.commitData.emit(editor)
        self.closeEditor.emit(editor, QAbstractItemDelegate.EndEditHint.NoHint)

    def setEditorData(self, editor, index) -> None:
        pos = editor.findData(index.data(Qt.ItemDataRole.EditRole))
        editor.setCurrentIndex(max(pos, 0))

    def setModelData(self, editor, model, index) -> None:
        model.setData(index, editor.currentData())
