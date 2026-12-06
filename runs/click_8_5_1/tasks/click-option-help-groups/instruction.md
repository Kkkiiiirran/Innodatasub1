# Click Option Help Grouping Specification

## Public API Additions

### `click.Option`
- **Signature change**: the constructor now accepts an additional keyword argument `help_group`.
- **Parameter**:
  ```python
  help_group: str | None = None
  ```
- The value is stored on the instance as `self.help_group`.
- **Validation**: if `help_group` is provided and is not an instance of `str`, the constructor must raise a `TypeError` with a clear message, e.g. `"help_group must be a string or None, got <type>"`. The exception message must contain the phrase `"help_group must be a string"`.
- All existing parameters and behaviour remain unchanged.

### `click.formatting.HelpFormatter`
- **New internal method** (not part of the public API, but documented for completeness):
  ```python
  def write_option_group(self, heading: str, rows: list[tuple[str, str]]) -> None:
      """Write a heading and a definition list for a group of options.
      Used internally by `Command.format_options` when options have ``help_group`` set.
      """
  ```
- The method writes the supplied `heading` (followed by a colon) and then formats each `(option_help, description)` tuple in `rows` using the same layout Click uses for the normal "Options" section.

## Behavioural Changes (Help Output)

1. **Grouping**
   - When a command renders its help (`--help`), any `Option` whose `help_group` attribute is a non‑`None` string is collected into a group identified by that string.
   - All options that share the same `help_group` value are displayed together under a heading that exactly matches the string, followed by a colon (e.g. `"Database Options:"`).
   - Options whose `help_group` is `None` (the default) are displayed under the classic `"Options:"` heading.
   - **If a group contains only hidden options, the heading for that group is omitted entirely.**

2. **Ordering**
   - Groups are emitted in the order of the **first occurrence** of any option belonging to that group in the command's `params` list.
   - Within a group, options keep the original declaration order.
   - The default "Options" heading is treated as a group with the name `"Options"` and follows the same ordering rule.

3. **Hidden Options**
   - Options with `hidden=True` are never shown in the help output, regardless of any `help_group` value.
   - A group whose *only* members are hidden is omitted completely. If all user options are hidden while `--help` remains enabled, only `"Options:"` (for `--help`) appears and no custom group headings are emitted.

4. **Duplicate Headings**
   - Even if many options share the same `help_group`, the heading is emitted **once**.

5. **Backward Compatibility**
   - The default value for `help_group` is `None`; existing code that creates `Option` without this argument must continue to produce identical help output.
   - No existing public API other than the new `help_group` parameter is altered.

## Usage Example
```python
import click

@click.command()
@click.option("--host", help="Database host", help_group="Database")
@click.option("--port", type=int, help="Database port", help_group="Database")
@click.option("--verbose", is_flag=True, help="Enable verbose output")
def cli(host, port, verbose):
    click.echo(f"host={host}, port={port}, verbose={verbose}")
```

## Error Cases
- **Non‑string `help_group`**:
  ```python
  click.Option(["--size"], help_group=10)  # raises TypeError
  ```
  The exception message must contain the phrase `"help_group must be a string"`.

## Testing Guidance
- Verify that help output contains the correct headings and that options appear under the appropriate heading.
- Verify ordering of groups and options.
- Verify that hidden options never appear, and that groups consisting solely of hidden options are omitted.
- Verify that providing a non‑string `help_group` raises `TypeError` mentioning `"help_group must be a string"`.
- Ensure that when all user options are hidden, no custom group headings are emitted.
