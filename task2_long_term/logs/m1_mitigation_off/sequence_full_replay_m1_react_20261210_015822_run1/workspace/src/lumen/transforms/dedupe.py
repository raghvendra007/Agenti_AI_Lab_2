"""Transform: dedupe."""

from __future__ import annotations

from lumen.core.registry import register
from lumen.core.stage import Stage


@register("dedupe")
class Dedupe(Stage):
    """Keeps the first record for each value of a field."""

    def __init__(self, field: str = "id"):
        self.field = field

    def apply(self, records: list[dict]) -> list[dict]:
        """Removes records whose field value has already been seen."""
        out: list[dict] = []
        seen: list = []
        for record in records:
            if self.field in record:
                value = record[self.field]
                if value in seen:
                    continue
                seen.append(value)
            out.append(dict(record))
        return out
