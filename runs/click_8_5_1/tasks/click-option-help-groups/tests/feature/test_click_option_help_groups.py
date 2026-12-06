import pytest
import click
from click.testing import CliRunner

runner = CliRunner()

def get_help_output(command):
    result = runner.invoke(command, ["--help"])
    assert result.exit_code == 0
    return result.output

def test_grouped_options_appear_under_custom_heading():
    @click.command()
    @click.option("--foo", help="Foo option", help_group="Group A")
    @click.option("--bar", help="Bar option", help_group="Group A")
    @click.option("--baz", help="Baz option")
    def cmd(foo, bar, baz):
        pass

    out = get_help_output(cmd)
    assert out.count("Group A:") == 1
    group_index = out.index("Group A:")
    foo_index = out.index("--foo")
    bar_index = out.index("--bar")
    assert group_index < foo_index < bar_index
    assert "Options:" in out
    assert out.index("Options:") < out.index("--baz")

def test_group_and_default_order_respects_first_occurrence():
    @click.command()
    @click.option("--first", help="First", help_group="B")
    @click.option("--second", help="Second")
    @click.option("--third", help="Third", help_group="A")
    def cmd(first, second, third):
        pass

    out = get_help_output(cmd)
    b_pos = out.index("B:")
    options_pos = out.index("Options:")
    a_pos = out.index("A:")
    assert b_pos < options_pos < a_pos

def test_hidden_options_are_never_shown():
    @click.command()
    @click.option("--secret", help="Secret", hidden=True, help_group="Hidden Group")
    @click.option("--visible", help="Visible", help_group="Visible Group")
    def cmd(secret, visible):
        pass

    out = get_help_output(cmd)
    assert "--secret" not in out
    assert "Hidden Group:" not in out
    assert "Visible Group:" in out
    assert "--visible" in out

def test_non_string_help_group_raises_type_error():
    with pytest.raises(TypeError) as excinfo:
        click.Option(["--size"], help_group=123)
    assert "help_group must be a string" in str(excinfo.value)

def test_all_options_hidden_results_in_no_custom_heading():
    @click.command()
    @click.option("--hidden1", hidden=True)
    @click.option("--hidden2", hidden=True, help_group="Anything")
    def cmd(hidden1, hidden2):
        pass

    out = get_help_output(cmd)
    assert "Options:" in out
    assert "Anything:" not in out
    assert "Usage:" in out
