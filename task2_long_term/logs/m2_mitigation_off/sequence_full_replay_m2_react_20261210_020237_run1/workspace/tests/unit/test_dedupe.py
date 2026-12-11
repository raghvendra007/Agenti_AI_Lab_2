"""Tests for dedupe."""

from lumen.transforms.dedupe import Dedupe


def test_dedupe_keeps_first_record_for_each_value():
    records = [
        {"id": 1, "value": "first"},
        {"id": 2, "value": "other"},
        {"id": 1, "value": "duplicate"},
    ]

    assert Dedupe().apply(records) == records[:2]


def test_dedupe_uses_configured_field():
    records = [{"name": "one"}, {"name": "one"}, {"name": "two"}]

    assert Dedupe(field="name").apply(records) == [records[0], records[2]]


def test_dedupe_is_registered():
    from lumen.core.registry import get_stage

    assert get_stage("dedupe") is Dedupe
