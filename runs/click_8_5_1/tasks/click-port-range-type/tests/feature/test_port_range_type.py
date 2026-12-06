import pytest
import click
from click.testing import CliRunner


class TestPortRangeParsing:
    """Test PortRange.convert() directly."""

    def test_default_valid_port(self):
        pr = click.PortRange()
        assert pr.convert("8080", None, None) == 8080

    def test_default_min_port(self):
        pr = click.PortRange()
        assert pr.convert("1", None, None) == 1

    def test_default_max_port(self):
        pr = click.PortRange()
        assert pr.convert("65535", None, None) == 65535

    def test_int_input(self):
        pr = click.PortRange()
        assert pr.convert(443, None, None) == 443

    def test_float_integer_value(self):
        pr = click.PortRange()
        assert pr.convert(8080.0, None, None) == 8080

    def test_non_numeric_string_raises(self):
        pr = click.PortRange()
        with pytest.raises(click.BadParameter) as exc_info:
            pr.convert("abc", None, None)
        assert "Invalid port number" in str(exc_info.value)

    def test_empty_string_raises(self):
        pr = click.PortRange()
        with pytest.raises(click.BadParameter) as exc_info:
            pr.convert("", None, None)
        assert "Invalid port number" in str(exc_info.value)

    def test_float_non_integer_raises(self):
        pr = click.PortRange()
        with pytest.raises(click.BadParameter) as exc_info:
            pr.convert(8080.5, None, None)
        assert "Invalid port number" in str(exc_info.value)

    def test_boolean_raises(self):
        pr = click.PortRange()
        with pytest.raises(click.BadParameter) as exc_info:
            pr.convert(True, None, None)
        assert "Invalid port number" in str(exc_info.value)

    def test_port_zero_raises(self):
        pr = click.PortRange()
        with pytest.raises(click.BadParameter) as exc_info:
            pr.convert("0", None, None)
        assert "Port must be between" in str(exc_info.value)

    def test_port_above_max_raises(self):
        pr = click.PortRange()
        with pytest.raises(click.BadParameter) as exc_info:
            pr.convert("65536", None, None)
        assert "Port must be between" in str(exc_info.value)


class TestPortRangeBounds:
    """Test custom min/max and open/closed bounds."""

    def test_custom_range_valid(self):
        pr = click.PortRange(min_port=1024, max_port=9000)
        assert pr.convert("1024", None, None) == 1024
        assert pr.convert("9000", None, None) == 9000
        assert pr.convert("5000", None, None) == 5000

    def test_custom_range_below_min(self):
        pr = click.PortRange(min_port=1024, max_port=9000)
        with pytest.raises(click.BadParameter) as exc_info:
            pr.convert("1023", None, None)
        assert "Port must be between" in str(exc_info.value)

    def test_custom_range_above_max(self):
        pr = click.PortRange(min_port=1024, max_port=9000)
        with pytest.raises(click.BadParameter) as exc_info:
            pr.convert("9001", None, None)
        assert "Port must be between" in str(exc_info.value)

    def test_min_open_excludes_min(self):
        pr = click.PortRange(min_port=100, max_port=200, min_open=True)
        with pytest.raises(click.BadParameter):
            pr.convert("100", None, None)
        assert pr.convert("101", None, None) == 101

    def test_max_open_excludes_max(self):
        pr = click.PortRange(min_port=100, max_port=200, max_open=True)
        with pytest.raises(click.BadParameter):
            pr.convert("200", None, None)
        assert pr.convert("199", None, None) == 199

    def test_both_open(self):
        pr = click.PortRange(min_port=100, max_port=200, min_open=True, max_open=True)
        with pytest.raises(click.BadParameter):
            pr.convert("100", None, None)
        with pytest.raises(click.BadParameter):
            pr.convert("200", None, None)
        assert pr.convert("101", None, None) == 101
        assert pr.convert("199", None, None) == 199


class TestPortRangeClamp:
    """Test clamp=True behavior."""

    def test_clamp_below_min(self):
        pr = click.PortRange(clamp=True)
        assert pr.convert("0", None, None) == 1
        assert pr.convert("-100", None, None) == 1

    def test_clamp_above_max(self):
        pr = click.PortRange(clamp=True)
        assert pr.convert("70000", None, None) == 65535

    def test_clamp_within_range_unchanged(self):
        pr = click.PortRange(clamp=True)
        assert pr.convert("8080", None, None) == 8080

    def test_clamp_with_min_open(self):
        pr = click.PortRange(min_port=100, max_port=200, min_open=True, clamp=True)
        assert pr.convert("50", None, None) == 101
        assert pr.convert("100", None, None) == 101

    def test_clamp_with_max_open(self):
        pr = click.PortRange(min_port=100, max_port=200, max_open=True, clamp=True)
        assert pr.convert("250", None, None) == 199
        assert pr.convert("200", None, None) == 199


class TestPortRangeMetavar:
    """Test get_metavar."""

    def test_default_metavar(self):
        pr = click.PortRange()
        assert pr.get_metavar(None, None) == "PORT"

    def test_custom_metavar(self):
        pr = click.PortRange(min_port=1024, max_port=9000)
        mv = pr.get_metavar(None, None)
        assert "1024" in mv
        assert "9000" in mv


class TestPortRangeCLI:
    """Test PortRange via CliRunner."""

    def test_cli_valid_port(self):
        @click.command()
        @click.option("--port", type=click.PORT_RANGE, default=8080)
        def cmd(port):
            click.echo(str(port))

        runner = CliRunner()
        result = runner.invoke(cmd, ["--port", "443"])
        assert result.exit_code == 0
        assert result.output.strip() == "443"

    def test_cli_default_port(self):
        @click.command()
        @click.option("--port", type=click.PORT_RANGE, default=8080)
        def cmd(port):
            click.echo(str(port))

        runner = CliRunner()
        result = runner.invoke(cmd, [])
        assert result.exit_code == 0
        assert result.output.strip() == "8080"

    def test_cli_invalid_port(self):
        @click.command()
        @click.option("--port", type=click.PORT_RANGE, default=8080)
        def cmd(port):
            click.echo(str(port))

        runner = CliRunner()
        result = runner.invoke(cmd, ["--port", "abc"])
        assert result.exit_code != 0
        assert "Invalid port number" in result.output

    def test_cli_out_of_range(self):
        @click.command()
        @click.option("--port", type=click.PORT_RANGE, default=8080)
        def cmd(port):
            click.echo(str(port))

        runner = CliRunner()
        result = runner.invoke(cmd, ["--port", "0"])
        assert result.exit_code != 0
        assert "Port must be between" in result.output

    def test_cli_clamp(self):
        @click.command()
        @click.option("--port", type=click.PortRange(clamp=True), default=8080)
        def cmd(port):
            click.echo(str(port))

        runner = CliRunner()
        result = runner.invoke(cmd, ["--port", "0"])
        assert result.exit_code == 0
        assert result.output.strip() == "1"

        result = runner.invoke(cmd, ["--port", "99999"])
        assert result.exit_code == 0
        assert result.output.strip() == "65535"

    def test_cli_custom_range(self):
        @click.command()
        @click.option("--port", type=click.PortRange(min_port=1024, max_port=65535), default=8080)
        def cmd(port):
            click.echo(str(port))

        runner = CliRunner()
        result = runner.invoke(cmd, ["--port", "80"])
        assert result.exit_code != 0
        assert "Port must be between" in result.output

        result = runner.invoke(cmd, ["--port", "1024"])
        assert result.exit_code == 0
        assert result.output.strip() == "1024"


class TestPortRangeExports:
    """Test that symbols are properly exported."""

    def test_port_range_in_click(self):
        assert hasattr(click, "PortRange")
        assert hasattr(click, "PORT_RANGE")

    def test_port_range_in_types(self):
        from click import types
        assert hasattr(types, "PortRange")
        assert hasattr(types, "PORT_RANGE")

    def test_port_range_is_paramtype(self):
        assert issubclass(click.PortRange, click.ParamType)

    def test_port_range_singleton(self):
        assert isinstance(click.PORT_RANGE, click.PortRange)

    def test_port_range_repr(self):
        pr = click.PortRange()
        r = repr(pr)
        assert "PortRange" in r
