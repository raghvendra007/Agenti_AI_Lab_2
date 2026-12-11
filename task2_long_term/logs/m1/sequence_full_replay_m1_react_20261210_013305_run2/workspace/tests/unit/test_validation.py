"""Tests for validation rules."""

from lumen.validation.rules import numeric_fields, required_fields, validate_all


def test_required_fields():
    assert required_fields({"a": 1}, ["a", "b"]) == ["b"]


def test_numeric_fields():
    record = {"integer": 3, "float": 2.5, "string": "4", "boolean": True}
    assert numeric_fields(record, ["integer", "float", "string", "boolean", "missing"]) == [
        "string",
        "boolean",
        "missing",
    ]


def test_validate_all():
    assert validate_all([{"a": 1}, {}], ["a"]) == ["record 1: missing a"]
