# Specification for `click.testing.Result` JSON helpers

**Module**: `click.testing`

### New public members
| Member | Signature | Return type | Description |
|--------|-----------|-------------|-------------|
| `Result.json` | `def json(self, encoding: str | None = None) -> Any` | any JSON‑decoded Python object | Decode the captured `stdout` of the `Result` using the provided *encoding* (or the `CliRunner`'s `charset` when `None`). The decoded text is then parsed with `json.loads`. Returns the resulting Python object. |
| `Result.assert_json_equal` | `def assert_json_equal(self, expected: Any, encoding: str | None = None) -> None` | `None` | Calls `Result.json()` (with the same *encoding* handling) and compares the parsed object to *expected* using `==`. If they differ, raises an `AssertionError` whose message contains a representation of both the actual and expected values. |

### Behaviour details
1. **Decoding**
   * If *encoding* is `None`, the `Result` uses the `CliRunner` that produced it (`Result.runner.charset`).
   * Supplying an unknown encoding propagates the standard `LookupError` from Python's codec lookup.
2. **Empty output**
   * When `stdout` is empty (i.e., `len(result.output) == 0`), `Result.json()` raises `click.BadParameter` with a message that includes the phrase **"JSON data is missing"**.
3. **Invalid JSON**
   * If the decoded text is not valid JSON, `Result.json()` raises `click.BadParameter`. The exception message must contain the original `json.JSONDecodeError` message (e.g., *"Expecting value"*).
4. **Successful parsing**
   * Returns the Python object produced by `json.loads` (e.g., `dict`, `list`, `str`, numbers, etc.).
5. **`assert_json_equal`**
   * First calls `Result.json()`; any `BadParameter` from that step is propagated unchanged.
   * If parsing succeeds but `actual != expected`, raises `AssertionError`. The error message must contain the string representations of both *actual* and *expected* (e.g., `"Actual: {...}, Expected: {...}"`).
   * If the objects are equal, the method returns silently (`None`).
6. **No side‑effects**
   * The helpers operate only on the captured `stdout`. They do not modify the `Result` or the underlying `CliRunner`.

### Usage examples
```python
import click
from click.testing import CliRunner

@click.command()
def hello():
    click.echo('{"msg": "hi", "count": 3}')

runner = CliRunner()
result = runner.invoke(hello)
# Parse JSON
payload = result.json()          # -> {"msg": "hi", "count": 3}
# Assert equality
result.assert_json_equal({"msg": "hi", "count": 3})
```

```python
# Using a custom encoding
@click.command()
def custom():
    click.echo('{"c": 1}'.encode('utf-16'))

runner = CliRunner()
result = runner.invoke(custom)
# Must specify the same encoding used for the bytes
payload = result.json(encoding='utf-16')
```

### Compatibility note
These helpers are **additive**. Existing attributes and methods of `click.testing.Result` must remain unchanged, and the current Click test suite (which does not use the new helpers) must continue to pass without modification.

---
**Error messages** (exact substrings to rely on in tests):
* Missing output → contains `"JSON data is missing"`.
* Invalid JSON → contains the original `json.JSONDecodeError` message (e.g., `"Expecting value"`).
* Assertion mismatch → contains both `"Actual:"` and `"Expected:"`.
