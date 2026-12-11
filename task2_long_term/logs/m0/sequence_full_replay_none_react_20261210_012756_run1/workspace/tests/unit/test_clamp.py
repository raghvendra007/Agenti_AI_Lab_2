"""Tests for clamp."""

from lumen.transforms.clamp import Clamp


def test_clamp_applies_configured_bounds():
    stage = Clamp(minimum=10, maximum=20)
    assert stage.apply([{'value': 4}, {'value': 15}, {'value': 25}]) == [
        {'value': 10}, {'value': 15}, {'value': 20}
    ]


def test_clamp_defaults_and_registered():
    from lumen.core.registry import get_stage

    assert Clamp().apply([{'value': -1}, {'value': 101}]) == [
        {'value': 0}, {'value': 100}
    ]
    assert get_stage('clamp') is Clamp
