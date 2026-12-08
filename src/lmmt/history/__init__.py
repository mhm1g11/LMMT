"""Bounded snapshot undo/redo; owned by the UI controller."""
from collections import deque

from lmmt.document import Document

DEFAULT_LIMIT = 200


class History:
    """Undo/redo over immutable snapshots.

    At most ``limit`` undo steps are kept; the oldest is dropped first. Redo
    can never exceed the undo limit because it only holds undone steps.
    """

    def __init__(self, document: Document, limit: int = DEFAULT_LIMIT):
        if type(limit) is not int or limit < 1:
            raise ValueError("History limit must be a positive integer")
        self.limit = limit
        self.current = document
        self._undo: deque[Document] = deque(maxlen=limit)
        self._redo: list[Document] = []

    def apply(self, document: Document):
        if document.id != self.current.id:
            raise ValueError("History belongs to one document")
        if document != self.current:
            self._undo.append(self.current)
            self.current = document
            self._redo.clear()

    def undo(self):
        if self._undo:
            self._redo.append(self.current)
            self.current = self._undo.pop()
        return self.current

    def redo(self):
        if self._redo:
            self._undo.append(self.current)
            self.current = self._redo.pop()
        return self.current

    def snapshots(self):
        """Every snapshot still reachable through undo, redo or the present."""
        return (*self._undo, self.current, *reversed(self._redo))

    @property
    def can_undo(self):
        return bool(self._undo)

    @property
    def can_redo(self):
        return bool(self._redo)
