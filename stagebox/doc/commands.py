"""Undo commands for patch edits and project edits."""
from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtGui import QUndoCommand

if TYPE_CHECKING:
    from stagebox.doc.document import Doc


class StateCommand(QUndoCommand):
    """Undo step for a change inside one act's patch."""

    def __init__(self, doc: "Doc", act_id: str, before: dict, after: dict, text: str, merge_id: int) -> None:
        super().__init__(text)
        self.doc, self.act_id, self.before, self.after, self._id = doc, act_id, before, after, merge_id
        self._first = True

    def id(self) -> int:
        return self._id

    def mergeWith(self, other: QUndoCommand) -> bool:
        if self._id == -1 or other.id() != self._id:
            return False
        self.after = other.after
        return True

    def undo(self) -> None:
        self.doc.restore_act(self.act_id, self.before)

    def redo(self) -> None:
        if self._first:            # change was already applied by Doc.edit
            self._first = False
            return
        self.doc.restore_act(self.act_id, self.after)


class MetaCommand(QUndoCommand):
    """Undo step for event info / days / schedule / adding or removing acts."""

    def __init__(self, doc: "Doc", before: dict, after: dict, text: str, merge_id: int) -> None:
        super().__init__(text)
        self.doc, self.before, self.after, self._id = doc, before, after, merge_id
        self._first = True

    def id(self) -> int:
        return self._id

    def mergeWith(self, other: QUndoCommand) -> bool:
        if self._id == -1 or other.id() != self._id:
            return False
        self.after = other.after
        return True

    def undo(self) -> None:
        self.doc.restore_meta(self.before)

    def redo(self) -> None:
        if self._first:
            self._first = False
            return
        self.doc.restore_meta(self.after)
