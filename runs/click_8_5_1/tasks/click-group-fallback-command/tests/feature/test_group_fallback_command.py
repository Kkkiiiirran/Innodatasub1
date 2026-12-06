import pytest
import click
from click.testing import CliRunner


def make_cli(fallback=None, hidden_fallback=False):
    """Build a CLI group with a known command and an optional fallback."""

    @click.group(fallback_command=fallback)
    def cli():
        """Test CLI."""

    @cli.command()
    def known():
        """A known command."""
        click.echo("known ran")

    @cli.command(hidden=hidden_fallback)
    @click.argument("name")
    def default(name):
        """Default/fallback handler."""
        click.echo(f"default ran with {name}")

    return cli


def test_fallback_invoked_for_unknown_subcommand():
    """Unknown subcommand triggers the fallback with the unknown name as first arg."""
    cli = make_cli(fallback="default")
    runner = CliRunner()
    result = runner.invoke(cli, ["nonexistent"])
    assert result.exit_code == 0
    assert "default ran with nonexistent" in result.output


def test_known_subcommand_still_works():
    """Known subcommands are unaffected by fallback configuration."""
    cli = make_cli(fallback="default")
    runner = CliRunner()
    result = runner.invoke(cli, ["known"])
    assert result.exit_code == 0
    assert "known ran" in result.output


def test_no_fallback_preserves_original_behavior():
    """Without fallback, unknown subcommand raises BadParameter (exit code 2)."""
    cli = make_cli(fallback=None)
    runner = CliRunner()
    result = runner.invoke(cli, ["nonexistent"])
    assert result.exit_code != 0
    # BadParameter results in exit code 2 in Click
    assert result.exit_code == 2


def test_fallback_set_via_set_fallback():
    """Fallback can be set after construction via set_fallback."""

    @click.group()
    def cli():
        """Test CLI."""

    @cli.command()
    @click.argument("name")
    def default(name):
        click.echo(f"default ran with {name}")

    cli.set_fallback("default")
    runner = CliRunner()
    result = runner.invoke(cli, ["unknown_cmd"])
    assert result.exit_code == 0
    assert "default ran with unknown_cmd" in result.output


def test_fallback_missing_command_raises_badparameter():
    """If fallback_command points to a non-existent command, BadParameter is raised."""
    cli = make_cli(fallback="does_not_exist")
    runner = CliRunner()
    result = runner.invoke(cli, ["nonexistent"])
    assert result.exit_code != 0
    # Should be a BadParameter (exit code 2)
    assert result.exit_code == 2


def test_recursive_fallback_raises_badparameter():
    """If unknown name equals fallback name, BadParameter is raised to avoid recursion."""

    @click.group(fallback_command="default")
    def cli():
        """Test CLI."""

    @click.group()
    def cli2():
        """Test CLI 2."""

    @cli2.command()
    @click.argument("name")
    def default(name):
        click.echo(f"default ran with {name}")

    # Set fallback to "default", then remove it from the registry
    cli2.set_fallback("default")
    del cli2.commands["default"]

    runner = CliRunner()
    result = runner.invoke(cli2, ["default"])
    # Should raise BadParameter (exit code 2) to avoid infinite recursion
    assert result.exit_code != 0
    assert result.exit_code == 2


def test_fallback_with_extra_arguments():
    """Extra arguments after the unknown subcommand are preserved."""

    @click.group(fallback_command="default")
    def cli():
        """Test CLI."""

    @cli.command()
    @click.argument("name")
    @click.argument("extra", nargs=-1)
    def default(name, extra):
        click.echo(f"name={name} extra={list(extra)}")

    runner = CliRunner()
    result = runner.invoke(cli, ["unknown", "arg1", "arg2"])
    assert result.exit_code == 0
    assert "name=unknown" in result.output
    assert "arg1" in result.output
    assert "arg2" in result.output
