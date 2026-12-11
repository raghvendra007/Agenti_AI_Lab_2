"""Tests for dedupe."""

from lumen.transforms.dedupe import Dedupe


def test_dedupe_keeps_first_record_for_each_field_value():
    records = [
        {"id": 1, "name": "first"},
        {"id": 2, "name": "second"},
        {"id": 1, "name": "duplicate"},
    ]

    assert Dedupe().apply(records) == records[:2]


def test_dedupe_uses_configured_field():
    records = [{"name": "same", "id": 1}, {"name": "same", "id": 2}]

    assert Dedupe(field="name").apply(records) == records[:1]


def test_dedupe_is_registered():
    from lumen.core.registry import get_stage

    assert get_stage("dedupe") is Dedupe
