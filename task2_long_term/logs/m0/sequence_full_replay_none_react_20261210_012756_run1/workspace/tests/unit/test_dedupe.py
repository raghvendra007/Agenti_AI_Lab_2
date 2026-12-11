"""Tests for dedupe."""

from lumen.transforms.dedupe import Dedupe


def test_dedupe_keeps_first_record_for_each_field_value():
    records = [
        {"id": 1, "name": "first"},
        {"id": 2, "name": "other"},
        {"id": 1, "name": "duplicate"},
    ]

    assert Dedupe().apply(records) == records[:2]


def test_dedupe_supports_a_custom_field():
    records = [{"group": "a", "id": 1}, {"group": "b", "id": 1}, {"group": "a", "id": 2}]

    assert Dedupe(field="group").apply(records) == records[:2]


def test_dedupe_is_registered():
    from lumen.core.registry import get_stage

    assert get_stage("dedupe") is Dedupe
