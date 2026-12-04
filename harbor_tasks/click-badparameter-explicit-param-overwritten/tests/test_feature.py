import click
from click.testing import CliRunner


def test_bad_parameter_retains_explicitly_supplied_parameter():
    def validate_country(ctx, param, value):
        if value == "France":
            region = next(
                parameter
                for parameter in ctx.command.params
                if parameter.name == "region"
            )
            raise click.BadParameter("region is required for France", param=region)
        return value

    @click.command()
    @click.option("--country", callback=validate_country)
    @click.option("--region")
    def shipping_options(country, region):
        pass

    result = CliRunner().invoke(
        shipping_options, ["--country", "France"], standalone_mode=False
    )

    assert isinstance(result.exception, click.BadParameter)
    expected_region = next(
        parameter
        for parameter in shipping_options.params
        if parameter.name == "region"
    )
    assert result.exception.param is expected_region
    assert result.exception.param.name == "region"
    assert result.exception.param.opts == ["--region"]


def test_bad_parameter_message_uses_explicitly_supplied_parameter():
    def validate_country(ctx, param, value):
        if value == "France":
            region = next(
                parameter
                for parameter in ctx.command.params
                if parameter.name == "region"
            )
            raise click.BadParameter("region is required for France", param=region)
        return value

    @click.command()
    @click.option("--country", callback=validate_country)
    @click.option("--region")
    def shipping_options(country, region):
        pass

    result = CliRunner().invoke(
        shipping_options, ["--country", "France"], standalone_mode=False
    )

    assert isinstance(result.exception, click.BadParameter)
    assert (
        result.exception.format_message()
        == "Invalid value for '--region': region is required for France"
    )
