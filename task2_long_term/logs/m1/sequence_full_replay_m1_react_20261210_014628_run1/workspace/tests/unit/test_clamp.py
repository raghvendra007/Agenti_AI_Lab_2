"""Tests for clamp."""

from lumen.core.registry import get_stage
from lumen.transforms.clamp import Clamp


def test_clamp_uses_default_range():
    """Values are bounded by the default range."""
    assert Clamp().apply([{"value": -5}, {"value": 50}, {"value": 125}]) == [
        {"value": 0}, {"value": 50}, {"value": 100}
    ]


def test_clamp_supports_configured_field_and_range():
    """The field and both bounds can be configured."""
    stage = Clamp(field="score", minimum=10, maximum=20)
    assert stage.apply([{"score": 5}, {"score": 15}, {"score": 25}]) == [
        {"score": 10}, {"score": 15}, {"score": 20}
    ]


def test_clamp_is_registered():
    """The transform is available under the clamp registry name."""
    assert get_stage("clamp") is Clamp
