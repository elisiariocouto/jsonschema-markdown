import builtins

import pytest
from click.testing import CliRunner

from jsonschema_markdown.main import cli

UNICODE_SCHEMA = "tests/schema-examples/unicode-content.json"


def test_cli_reads_unicode_file():
    result = CliRunner().invoke(cli, [UNICODE_SCHEMA])

    assert result.exit_code == 0
    assert "Café Menu — Spécialités" in result.output
    assert "日本語の説明" in result.output


def test_cli_reads_unicode_stdin():
    with open(UNICODE_SCHEMA, "r", encoding="utf-8") as f:
        schema = f.read()

    result = CliRunner().invoke(cli, ["-"], input=schema)

    assert result.exit_code == 0
    assert "Café Menu — Spécialités" in result.output


def test_cli_reads_unicode_with_non_utf8_locale(monkeypatch):
    """The CLI must not depend on the platform's default encoding.

    Emulates Windows, where locale.getpreferredencoding() is typically cp1252 and
    an implicit text-mode open() would raise UnicodeDecodeError on a UTF-8 schema.
    """
    original_open = builtins.open

    def cp1252_default_open(*args, **kwargs):
        mode = kwargs.get("mode", args[1] if len(args) > 1 else "r")
        if "b" not in mode and not kwargs.get("encoding"):
            kwargs["encoding"] = "cp1252"
        return original_open(*args, **kwargs)

    monkeypatch.setattr(builtins, "open", cp1252_default_open)

    result = CliRunner().invoke(cli, [UNICODE_SCHEMA])

    assert result.exit_code == 0, result.exception
    assert "Café Menu — Spécialités" in result.output


def test_cli_rejects_invalid_json_file(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text("{not valid json", encoding="utf-8")

    result = CliRunner().invoke(cli, [str(bad)])

    assert result.exit_code == 2
    assert "Invalid value for 'FILENAME': invalid JSON" in result.output
    assert "Expecting property name enclosed in double quotes" in result.output


def test_cli_rejects_invalid_json_stdin():
    result = CliRunner().invoke(cli, ["-"], input="{not valid json")

    assert result.exit_code == 2
    assert "Invalid value for 'FILENAME': invalid JSON" in result.output


@pytest.mark.parametrize("document", ["[1, 2]", '"a string"', "42", "true", "null"])
def test_cli_rejects_non_object_json(document):
    result = CliRunner().invoke(cli, ["-"], input=document)

    assert result.exit_code == 2
    assert (
        "Invalid value for 'FILENAME': expected a JSON object at the top level"
        in result.output
    )


@pytest.mark.parametrize("value", [False, 0, "", None, [], 42, True, "example"])
def test_cli_documents_constant_values(value):
    import json

    result = CliRunner().invoke(
        cli, ["-", "--no-footer"], input=json.dumps({"const": value})
    )

    assert result.exit_code == 0
    assert f"**Possible Values:** {json.dumps(value)}" in result.output


def test_cli_omits_possible_values_when_no_const_is_present():
    result = CliRunner().invoke(cli, ["-", "--no-footer"], input='{"type": "string"}')

    assert result.exit_code == 0
    assert "**Possible Values:**" not in result.output


def test_cli_documents_empty_object_constant_and_property_restriction():
    result = CliRunner().invoke(
        cli,
        ["-", "--no-footer"],
        input='{"type":"object","const":{},"additionalProperties":false}',
    )
    assert result.exit_code == 0
    assert "Additional properties are not allowed." in result.output
    assert "**Possible Values:** {}" in result.output


@pytest.mark.parametrize("additional_properties", [{}, True, {"type": "string"}])
@pytest.mark.parametrize("const", [{}, {"mode": "auto"}])
def test_cli_does_not_warn_for_allowed_additional_properties(
    additional_properties, const
):
    import json

    document = {
        "type": "object",
        "const": const,
        "additionalProperties": additional_properties,
    }
    result = CliRunner().invoke(cli, ["-", "--no-footer"], input=json.dumps(document))

    assert result.exit_code == 0
    assert "Additional properties are not allowed." not in result.output
    assert f"**Possible Values:** {json.dumps(const)}" in result.output


def test_cli_preserves_property_documentation_with_constant():
    import json

    document = {
        "type": "object",
        "const": {},
        "properties": {
            "legacyMode": {
                "type": "boolean",
                "deprecated": True,
                "description": "Removed in v2",
            },
        },
        "additionalProperties": False,
    }
    result = CliRunner().invoke(cli, ["-", "--no-footer"], input=json.dumps(document))

    assert result.exit_code == 0
    assert "Additional properties are not allowed." in result.output
    assert "**Possible Values:** {}" in result.output
    assert "legacyMode" in result.output
    assert "Removed in v2" in result.output
    assert "| Property |" in result.output


def test_cli_documents_truthy_constant_with_boolean_property_schema():
    result = CliRunner().invoke(
        cli,
        ["-", "--no-footer"],
        input='{"type":"object","const":{"mode":"auto"},"properties":{"mode":{"type":"string"},"legacyMode":false}}',
    )

    assert result.exit_code == 0, result.exception
    assert '**Possible Values:** {"mode": "auto"}' in result.output
