"""Tests for dedupe."""

from lumen.transforms.dedupe import Dedupe


def test_dedupe_keeps_first_record_for_each_id():
    records = [
        {"id": 1, "value": "first"},
        {"id": 2, "value": "other"},
        {"id": 1, "value": "duplicate"},
    ]

    assert Dedupe().apply(records) == records[:2]


def test_dedupe_can_use_another_field():
    records = [{"name": "same", "value": 1}, {"name": "same", "value": 2}]

    assert Dedupe(field="name").apply(records) == records[:1]


def test_dedupe_is_registered():
    from lumen.core.registry import get_stage

    assert get_stage("dedupe") is Dedupe
