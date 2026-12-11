"""Transform: dedupe."""

from __future__ import annotations

from lumen.core.registry import register
from lumen.core.stage import Stage


@register("dedupe")
class Dedupe(Stage):
    """Keeps the first record for each value in a field."""

    def __init__(self, field: str = "id"):
        self.field = field

    def apply(self, records: list[dict]) -> list[dict]:
        """Removes records with a field value already seen."""
        seen: list[object] = []
        out: list[dict] = []
        for record in records:
            value = record.get(self.field)
            if value in seen:
                continue
            seen.append(value)
            out.append(dict(record))
        return out
