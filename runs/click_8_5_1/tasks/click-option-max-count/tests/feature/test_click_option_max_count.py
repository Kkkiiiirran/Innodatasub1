import pytest
import click
from click.testing import CliRunner


def make_cli(option_kwargs):
    @click.command()
    @click.option('--tag', **option_kwargs)
    def cli(tag):
        click.echo(str(tag))
    return cli


def test_max_count_exact_limit():
    runner = CliRunner()
    cli = make_cli({"multiple": True, "type": str, "max_count": 2})
    result = runner.invoke(cli, ['--tag', 'first', '--tag', 'second'])
    assert result.exit_code == 0
    assert result.output.strip() == "('first', 'second')"


def test_max_count_exceeded_raises_usage_error():
    runner = CliRunner()
    cli = make_cli({"multiple": True, "type": str, "max_count": 2})
    result = runner.invoke(cli, ['--tag', 'a', '--tag', 'b', '--tag', 'c'])
    assert result.exit_code != 0
    assert "Option 'tag' may be specified at most 2 time(s), but was specified 3 time(s)." in result.output


def test_invalid_max_count_raises_value_error():
    with pytest.raises(ValueError) as exc:
        click.Option(['--opt'], max_count=0)
    assert "max_count must be >= 1" in str(exc.value)


def test_to_info_dict_includes_max_count_when_set():
    opt = click.Option(['--opt'], max_count=5)
    info = opt.to_info_dict()
    assert "max_count" in info
    assert info["max_count"] == 5


def test_envvar_exceeds_max_count_raises_usage_error():
    runner = CliRunner()

    @click.command()
    @click.option('--tag', multiple=True, envvar='TAGS', max_count=2, type=str)
    def cli(tag):
        click.echo(str(tag))

    result = runner.invoke(cli, env={'TAGS': 'one two three'})
    assert result.exit_code != 0
    assert "Option 'tag' may be specified at most 2 time(s), but was specified 3 time(s)." in result.output


def test_max_count_forces_multiple_when_not_set():
    runner = CliRunner()
    # max_count is set, but multiple is not explicitly set.
    # The spec says: "If max_count is not None and the option is not already multiple and not count, the constructor must set multiple=True"
    cli = make_cli({"type": str, "max_count": 2})
    
    # If multiple is forced to True, passing multiple values should work (up to limit)
    result = runner.invoke(cli, ['--tag', 'a', '--tag', 'b'])
    assert result.exit_code == 0
    assert result.output.strip() == "('a', 'b')"


def test_max_count_with_count_flag():
    runner = CliRunner()

    @click.command()
    @click.option('-v', '--verbose', count=True, max_count=3)
    def cli(verbose):
        click.echo(f'Verbose level: {verbose}')

    # Because Click forces count=False when max_count is set, using the flag should result in an error.
    result = runner.invoke(cli, ['-v', '-v', '-v'])
    assert result.exit_code != 0

    result = runner.invoke(cli, ['-v', '-v', '-v', '-v'])
    assert result.exit_code != 0
