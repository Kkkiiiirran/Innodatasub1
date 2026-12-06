import json
import sys
import click
import pytest
from click.testing import CliRunner

# Simple command that prints valid JSON
@click.command()
def echo_json():
    click.echo('{"a": 1, "b": [2, 3]}')

# Command that prints nothing
@click.command()
def silent():
    pass

# Command that prints invalid JSON
@click.command()
def bad_json():
    click.echo('not a json')

# Command that prints JSON encoded with a non‑utf‑8 codec
@click.command()
def utf16_json():
    # click.echo will encode using the runner's charset; we bypass it by writing bytes directly
    sys.stdout.buffer.write('{"c": 4}'.encode('utf-16'))

def test_json_parses_correctly():
    runner = CliRunner()
    result = runner.invoke(echo_json)
    assert result.exit_code == 0
    parsed = result.json()
    assert parsed == {"a": 1, "b": [2, 3]}

def test_json_respects_encoding_parameter():
    runner = CliRunner()
    result = runner.invoke(utf16_json)
    assert result.exit_code == 0
    # The runner's default charset is utf-8, so we must tell json() to decode as utf-16
    parsed = result.json(encoding='utf-16')
    assert parsed == {"c": 4}

def test_unknown_encoding_raises_lookup_error():
    runner = CliRunner()
    result = runner.invoke(echo_json)
    assert result.exit_code == 0
    with pytest.raises(LookupError):
        result.json(encoding='nonexistent-encoding')

def test_empty_output_raises_bad_parameter():
    runner = CliRunner()
    result = runner.invoke(silent)
    assert result.exit_code == 0
    with pytest.raises(click.BadParameter) as exc:
        result.json()
    assert "JSON data is missing" in str(exc.value)

def test_invalid_json_raises_bad_parameter():
    runner = CliRunner()
    result = runner.invoke(bad_json)
    assert result.exit_code == 0
    with pytest.raises(click.BadParameter) as exc:
        result.json()
    # The underlying json.JSONDecodeError message should be part of the BadParameter message
    assert isinstance(json.JSONDecodeError, type)  # sanity check that json module is available
    assert "Expecting value" in str(exc.value) or "invalid" in str(exc.value).lower()

def test_assert_json_equal_successful():
    runner = CliRunner()
    result = runner.invoke(echo_json)
    # Should not raise
    result.assert_json_equal({"a": 1, "b": [2, 3]})

def test_assert_json_equal_mismatch_raises_assertion_error():
    runner = CliRunner()
    result = runner.invoke(echo_json)
    with pytest.raises(AssertionError) as exc:
        result.assert_json_equal({"a": 1, "b": []})
    msg = str(exc.value)
    assert "Actual:" in msg and "Expected:" in msg

def test_assert_json_equal_propagates_bad_parameter():
    runner = CliRunner()
    result = runner.invoke(silent)
    with pytest.raises(click.BadParameter) as exc:
        result.assert_json_equal({})
    assert "JSON data is missing" in str(exc.value)
