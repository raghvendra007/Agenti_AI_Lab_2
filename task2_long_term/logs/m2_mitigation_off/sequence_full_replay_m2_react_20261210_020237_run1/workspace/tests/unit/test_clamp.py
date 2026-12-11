"""Tests for clamp."""

from lumen.transforms.clamp import Clamp


def test_clamp_applies_default_bounds_and_field():
    stage = Clamp()
    assert stage.apply([{"value": -5}, {"value": 45}, {"value": 120}]) == [
        {"value": 0},
        {"value": 45},
        {"value": 100},
    ]


def test_clamp_supports_custom_bounds_and_field():
    stage = Clamp(field="score", minimum=10, maximum=20)
    assert stage.apply([{"score": 4}, {"score": 15}, {"score": 24}]) == [
        {"score": 10},
        {"score": 15},
        {"score": 20},
    ]


def test_clamp_is_registered():
    from lumen.core.registry import get_stage

    assert get_stage("clamp") is Clamp
