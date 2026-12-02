"""Snapshot undo/redo; owned by the future UI controller."""
from lmmt.document import Document


class History:
    def __init__(self, document: Document):
        self.current = document
        self._undo: list[Document] = []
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


    @property
    def can_undo(self):
        return bool(self._undo)

    @property
    def can_redo(self):
        return bool(self._redo)
