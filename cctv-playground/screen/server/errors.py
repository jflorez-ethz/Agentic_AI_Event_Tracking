"""The one error the server answers with: a plain sentence and a status."""
from __future__ import annotations


class Refused(Exception):
    """A request the server will not serve, with one plain sentence for the person."""

    def __init__(self, sentence: str, status: int = 400):
        super().__init__(sentence)
        self.sentence, self.status = sentence, status
