# Add `PortRange` ParamType for validating TCP/UDP port numbers

## Overview

Add a new `ParamType` subclass named `PortRange` to `click.types` that parses and validates TCP/UDP port numbers. Export a module-level singleton `PORT_RANGE` with default parameters. Re-export both symbols from `click/__init__.py`.

## Target Files

- `src/click/types.py` — define `PortRange` class and `PORT_RANGE` singleton
- `src/click/__init__.py` — re-export `PortRange` and `PORT_RANGE`

## Public API

### Class: `PortRange`

```python
class PortRange(ParamType[int]):
    def __init__(
        self,
        min_port: int = 1,
        max_port: int = 65535,
        min_open: bool = False,
        max_open: bool = False,
        clamp: bool = False,
    ) -> None: ...

    def convert(
        self,
        value: t.Any,
        param: t.Optional["Parameter"],
        ctx: t.Optional[Context],
    ) -> int: ...

    def get_metavar(
        self,
        param: t.Optional["Parameter"],
        ctx: t.Optional[Context],
    ) -> str: ...

    def __repr__(self) -> str: ...
```

### Module-level singleton

```python
PORT_RANGE: PortRange = PortRange()
```

## Behavior Specification

### Parsing and Validation

1. **Accepted input types**: `int`, `str` (containing a valid integer), and numeric types that can be losslessly converted to `int` (e.g., `float` with integer value like `8080.0`).
2. **Rejected input types**:
   - Non-numeric strings (e.g., `'abc'`, `''`) → raise `click.BadParameter` with message containing `'Invalid port number'`.
   - Floats with non-integer values (e.g., `8080.5`) → raise `click.BadParameter` with message containing `'Invalid port number'`.
   - Booleans (`True`/`False`) → raise `click.BadParameter` with message containing `'Invalid port number'`.
3. **Range validation** (after successful integer conversion):
   - Default range: `1` to `65535` (inclusive on both ends by default).
   - `min_port` / `max_port` define the bounds.
   - `min_open=True` makes the lower bound exclusive (i.e., `min_port` itself is invalid).
   - `max_open=True` makes the upper bound exclusive (i.e., `max_port` itself is invalid).
   - If the value is out of range and `clamp=False` (default), raise `click.BadParameter` with message containing `'Port must be between'`.
   - If `clamp=True`, clamp the value to the nearest valid bound instead of raising.

### Clamping Rules

- If value < effective minimum: clamp to effective minimum.
  - Effective minimum = `min_port` if `min_open=False`, else `min_port + 1`.
- If value > effective maximum: clamp to effective maximum.
  - Effective maximum = `max_port` if `max_open=False`, else `max_port - 1`.

### `get_metavar`

- Returns `'PORT'` when using default bounds (`min_port=1`, `max_port=65535`).
- Returns `'PORT[min-max]'` (e.g., `'PORT[100-900]`') when custom bounds are set.

### `__repr__`

- Should return a string that identifies the class and its parameters, e.g., `"<PortRange 1-65535>"` or similar. The exact format is flexible but must include the class name and the range.

## Usage Examples

```python
import click

@click.command()
@click.option('--port', type=click.PORT_RANGE, default=8080, help='Server port')
def server(port):
    click.echo(f'Listening on port {port}')

# CLI: server --port 8080  →  Listening on port 8080
# CLI: server --port 0     →  Error: Port must be between 1 and 65535
# CLI: server --port abc   →  Error: Invalid port number: abc
```

Custom range:

```python
@click.command()
@click.option('--port', type=click.PortRange(min_port=1024, max_port=65535), default=8080)
def server(port):
    click.echo(f'Port: {port}')

# CLI: server --port 80    →  Error: Port must be between 1024 and 65535
# CLI: server --port 1024  →  Port: 1024
```

Clamping:

```python
@click.command()
@click.option('--port', type=click.PortRange(clamp=True), default=8080)
def server(port):
    click.echo(f'Port: {port}')

# CLI: server --port 0     →  Port: 1
# CLI: server --port 99999 →  Port: 65535
```

## Error Messages

- Invalid (non-numeric) input: `BadParameter` with message matching pattern `'Invalid port number: <value>'`.
- Out-of-range (no clamp): `BadParameter` with message matching pattern `'Port must be between <min> and <max>'` where `<min>` and `<max>` are the effective bounds (accounting for open/closed).

## Constraints

- Do NOT modify any existing `ParamType`, `Option`, `Command`, `Context`, or other Click components.
- Do NOT change existing behavior of `IntRange`, `FloatRange`, or any other type.
- `PortRange` must be a subclass of `ParamType[int]` so it integrates with Click's type system.
- The `PORT_RANGE` singleton must be importable as `click.PORT_RANGE` and `click.types.PORT_RANGE`.
- `PortRange` must be importable as `click.PortRange` and `click.types.PortRange`.
- All behavior must be deterministic: same input always produces the same output or the same error.
- No network or filesystem access is required or permitted.
