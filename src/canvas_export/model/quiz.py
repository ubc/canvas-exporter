from __future__ import annotations

from dataclasses import dataclass

from canvas_export.model.rows import QuizRow


@dataclass
class Quiz:
    raw: QuizRow

    @property
    def id(self) -> str:
        return str(self.raw["id"])

    @property
    def title(self) -> str:
        return self.raw.get("title") or f"Quiz {self.id}"

    @property
    def description(self) -> str:
        return self.raw.get("description") or ""
