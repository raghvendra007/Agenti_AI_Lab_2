"""Tests for dedupe."""

from lumen.transforms.dedupe import Dedupe


def test_dedupe_keeps_first_record_for_each_id():
    stage = Dedupe()
    records = [
        {"id": 1, "value": "first"},
        {"id": 2, "value": "second"},
        {"id": 1, "value": "duplicate"},
    ]

    assert stage.apply(records) == records[:2]


def test_dedupe_uses_configured_field():
    stage = Dedupe(field="name")
    records = [{"id": 1, "name": "same"}, {"id": 2, "name": "same"}]

    assert stage.apply(records) == records[:1]


def test_dedupe_is_registered():
    from lumen.core.registry import get_stage

    assert get_stage("dedupe") is Dedupe
