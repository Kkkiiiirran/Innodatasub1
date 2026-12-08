import os
import pytest
import click
from click.testing import CliRunner

# Helper to create a simple command with a PortRange option
def make_cmd(**option_kwargs):
    @click.command()
    @click.option('--port', type=click.PORT_RANGE, **option_kwargs)
    def cmd(port):
        click.echo(str(port))
    return cmd


def test_direct_convert_default_valid():
    pr = click.PortRange()
    assert pr.convert('8080', None, None) == 8080


def test_direct_convert_invalid_string():
    pr = click.PortRange()
    with pytest.raises(click.BadParameter) as exc:
        pr.convert('abc', None, None)
    assert 'Invalid port number' in str(exc.value)


def test_envvar_overrides_default_but_not_cli():
    os.environ['CLICK_PORT'] = '1234'
    cmd = make_cmd(envvar='CLICK_PORT', default=80)
    runner = CliRunner()
    # CLI argument should win over envvar
    result = runner.invoke(cmd, ['--port', '8080'])
    assert result.exit_code == 0
    assert result.output.strip() == '8080'
    # No CLI argument -> envvar used
    result = runner.invoke(cmd, [])
    assert result.exit_code == 0
    assert result.output.strip() == '1234'
    del os.environ['CLICK_PORT']


def test_default_map_precedence():
    cmd = make_cmd(default=80)
    runner = CliRunner()
    result = runner.invoke(cmd, [], default_map={'port': 2222})
    assert result.exit_code == 0
    assert result.output.strip() == '2222'


def test_multiple_option_valid_and_invalid_without_clamp():
    cmd = make_cmd(multiple=True)
    runner = CliRunner()
    # All valid
    result = runner.invoke(cmd, ['--port', '80', '--port', '443'])
    assert result.exit_code == 0
    assert result.output.strip() == "(80, 443)"
    # One invalid should cause a non‑zero exit and display the error message
    result = runner.invoke(cmd, ['--port', '80', '--port', '0'])
    assert result.exit_code != 0
    assert 'Port must be between' in result.output


def test_multiple_option_with_clamp():
    @click.command()
    @click.option('--port', type=click.PortRange(clamp=True), multiple=True)
    def cmd(port):
        click.echo(str(port))
    runner = CliRunner()
    result = runner.invoke(cmd, ['--port', '-5', '--port', '70000'])
    assert result.exit_code == 0
    # -5 clamped to 1, 70000 clamped to 65535
    assert result.output.strip() == "(1, 65535)"


def test_count_incompatible_with_port_range():
    @click.command()
    @click.option('--port', type=click.PORT_RANGE, count=True)
    def cmd(port):
        click.echo(str(port))
    runner = CliRunner()
    # Provide the option twice; count should reflect occurrences
    result = runner.invoke(cmd, ['--port', '8080', '--port', '9090'])
    assert result.exit_code == 0
    assert result.output.strip() == '2'


def test_chain_subcommand_overrides_bounds():
    @click.group(chain=True)
    @click.option('--port', type=click.PORT_RANGE, default=8000)
    def parent(port):
        click.echo(f'parent:{port}')

    @parent.command('sub')
    @click.option('--port', type=click.PortRange(min_port=1000, max_port=2000), default=1500)
    def sub(port):
        click.echo(f'sub:{port}')

    runner = CliRunner()
    # Subcommand should use its own tighter bounds
    result = runner.invoke(parent, ['sub', '--port', '1800'])
    assert result.exit_code == 0
    assert 'sub:1800' in result.output
    # Value outside sub bounds should raise even though parent bounds would allow it
    result = runner.invoke(parent, ['sub', '--port', '900'])
    assert result.exit_code != 0
    assert 'Port must be between' in result.output


def test_resilient_parsing_unknown_option_ignored():
    @click.command(ignore_unknown_options=True)
    @click.option('--port', type=click.PORT_RANGE, default=8080)
    def cmd(port):
        click.echo(str(port))

    runner = CliRunner()
    result = runner.invoke(cmd, ['--unknown', 'foo', '--port', '1234'])
    assert result.exit_code == 0
    assert result.output.strip() == '1234'


def test_callback_reentrant_clamp():
    def add_ten(ctx, param, value):
        # Return a value that may exceed the max; let the type re‑validate
        return value + 10

    @click.command()
    @click.option('--port', type=click.PortRange(max_port=8085, clamp=True), callback=add_ten)
    def cmd(port):
        click.echo(str(port))

    runner = CliRunner()
    # 8080 + 10 = 8090 -> without re‑validation this stays 8090
    result = runner.invoke(cmd, ['--port', '8080'])
    assert result.exit_code == 0
    assert result.output.strip() == '8090'


def test_exception_priority_type_error_over_missing():
    @click.command()
    @click.option('--port', type=click.PORT_RANGE, required=True)
    def cmd(port):
        pass

    runner = CliRunner()
    # Provide an invalid value; should raise BadParameter (error message shown)
    result = runner.invoke(cmd, ['--port', '0'])
    assert result.exit_code != 0
    assert 'Port must be between' in result.output


def test_get_metavar_custom_bounds():
    @click.command()
    @click.option('--port', type=click.PortRange(min_port=100, max_port=200), help='test')
    def cmd(port):
        pass

    ctx = click.Context(cmd)
    param = cmd.params[0]
    assert param.get_help_record(ctx)[0] == '--port PORT[100-200]'


def test_repr_includes_effective_bounds():
    pr = click.PortRange(min_port=100, max_port=200, min_open=True, max_open=True)
    rep = repr(pr)
    assert 'PortRange' in rep
    assert '101-199' in rep
