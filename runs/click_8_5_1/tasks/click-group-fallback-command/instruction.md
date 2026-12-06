## Feature: Add fallback subcommand support to `click.Group`

### Overview

Add a new optional parameter `fallback_command` to `click.Group` and a corresponding method `Group.set_fallback` that allows a group to define a "fallback" subcommand. When a user invokes a subcommand name that does not exist in the group, Click will invoke the fallback command instead of raising `BadParameter`. The unknown subcommand token is injected as the first argument to the fallback command.

### Target File
- `src/click/core.py`

### Public API

#### `Group.__init__` new parameter
```python
def __init__(
    self,
    name: str,
    commands: Optional[Mapping[str, Command]] = None,
    invoke_without_command: bool = False,
    no_args_is_help: bool = False,
    subcommand_metavar: str = None,
    chain: bool = False,
    result_callback: Optional[Callable] = None,
    fallback_command: Optional[str] = None,  # NEW
    **kwargs,
) -> None:
```
- **fallback_command**: The name of an existing subcommand in this group that should be invoked when an unknown subcommand is given. Defaults to `None` (no fallback; original behavior preserved).

#### `Group.set_fallback`
```python
def set_fallback(self, command_name: str) -> None:
```
Sets the fallback command by name. The command must already be registered in the group. This can be called after construction to change or set the fallback.

### Observable Behavior
1. **Happy path**: When a user invokes a subcommand name that does not exist in the group, and a `fallback_command` is configured, Click invokes the fallback command. The unknown subcommand token is passed as the first argument to the fallback command. All remaining CLI arguments are preserved in order after the injected token.
2. **No fallback configured**: If `fallback_command` is `None` (the default), the original Click behavior is retained: an unknown subcommand raises `click.BadParameter`. In Click this results in an exit code of **2**.
3. **Fallback can be hidden**: The fallback command may be a hidden command (i.e., not shown in help). It will still be invoked when triggered by an unknown name.
4. **Fallback can be a Group**: The fallback command can itself be a `Group`. In that case, the usual group resolution rules apply after the unknown name has been injected as the first argument.
5. **Set at construction or later**: The fallback can be set via the `fallback_command` parameter in `__init__` or later via `Group.set_fallback()`.

### Edge Cases and Errors
1. **Missing fallback command**: If `fallback_command` is set to a name that is not present in the group's command registry, invoking an unknown subcommand raises `click.BadParameter` with a message indicating the missing fallback command. The message should contain the name of the missing fallback command. This error also results in exit code **2**.
2. **Exception propagation**: If the fallback command's own `invoke` raises an exception, the exception propagates unchanged (no additional wrapping).
3. **Recursive fallback**: If the fallback command name is the same as the unknown subcommand name (i.e., the user typed the fallback command's own name but it was not found — this can happen if the command was removed or if there is a naming conflict), a `click.BadParameter` is raised to avoid infinite recursion. Specifically, if the unknown command name equals the fallback command name, raise `click.BadParameter`. This error results in exit code **2**.
4. **Default behavior preserved**: When `fallback_command` is `None` (default), all existing behavior is unchanged. All existing Click tests must continue to pass.

### Usage Examples
```python
import click

@click.group(fallback_command="default")
def cli():
    """My CLI."""

@cli.command()
@click.argument("name")
def default(name):
    """Default handler."""
    click.echo(f"Handling: {name}")

@cli.command()
def known():
    """A known command."""
    click.echo("Known command ran")

# Invoking `cli unknown_sub` will invoke `default` with argument "unknown_sub"
# Invoking `cli known` will invoke `known`
```
```python
# Setting fallback after construction
group = click.Group()

group.command()(my_command)
group.set_fallback("my_command")
```

### Non-Regression Note
The new parameter defaults to `None`, so no existing code paths are affected unless `fallback_command` is explicitly set. All existing Click tests must continue to pass unchanged.

### Implementation Notes
- Store the fallback command name on the `Group` instance (e.g., `self._fallback_command` or similar).
- In the group's `invoke` method (or wherever unknown subcommands are resolved), check if a fallback is configured before raising `BadParameter` for an unknown command.
- If a fallback is configured, verify it exists in the command registry. If not, raise `BadParameter` with a clear message.
- If the unknown command name equals the fallback command name, raise `BadParameter` to prevent recursion.
- Inject the unknown command name as the first argument to the fallback command's invocation.
- `set_fallback` should simply update the stored fallback command name.

### Exit‑Code Summary for Errors
| Error type | Raised exception | Click exit code |
|------------|------------------|-----------------|
| Unknown subcommand without fallback | `click.BadParameter` | **2** |
| Missing fallback command | `click.BadParameter` | **2** |
| Recursive fallback detection | `click.BadParameter` | **2** |
