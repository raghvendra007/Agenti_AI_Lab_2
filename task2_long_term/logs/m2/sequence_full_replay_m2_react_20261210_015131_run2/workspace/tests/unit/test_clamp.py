"""Tests for clamp."""

from lumen.transforms.clamp import Clamp


def test_clamp_applies_default_range():
    """Clips values below and above the default range."""
    stage = Clamp()
    records = [{'value': -5, 'id': 1}, {'value': 45, 'id': 2}, {'value': 150, 'id': 3}]

    assert stage.apply(records) == [
        {'value': 0, 'id': 1},
        {'value': 45, 'id': 2},
        {'value': 100, 'id': 3},
    ]


def test_clamp_supports_custom_field_and_range():
    """Clips the selected field to custom bounds."""
    stage = Clamp(field='score', minimum=10, maximum=20)

    assert stage.apply([{'score': 5}, {'score': 15}, {'score': 25}]) == [
        {'score': 10}, {'score': 15}, {'score': 20}
    ]


def test_clamp_is_registered():
    """Registers the transform under its pipeline name."""
    from lumen.core.registry import get_stage

    assert get_stage('clamp') is Clamp
