"""Tests for clamp."""

from lumen.transforms.clamp import Clamp


def test_clamp_applies_default_bounds():
    records = [{"value": -5}, {"value": 42}, {"value": 150}]

    assert Clamp().apply(records) == [{"value": 0}, {"value": 42}, {"value": 100}]


def test_clamp_supports_custom_field_and_bounds():
    records = [{"score": 2}, {"score": 8}, {"score": 20}]

    assert Clamp(field="score", minimum=5, maximum=10).apply(records) == [
        {"score": 5},
        {"score": 8},
        {"score": 10},
    ]


def test_clamp_is_registered():
    from lumen.core.registry import get_stage

    assert get_stage("clamp") is Clamp
