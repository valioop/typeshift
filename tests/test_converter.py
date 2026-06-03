"""Tests for valioop-typeshift: conversions, piping, round-trips, and adapter."""

from __future__ import annotations

import itertools
from pathlib import Path

import pytest
from click.testing import CliRunner

from valioop.core.contracts import DataResult, Phase, Status
from valioop.typeshift import convert, convert_to_result
from valioop.typeshift.adapter import TypeshiftAdapter, get_adapter
from valioop.typeshift.cli import main
from valioop.typeshift.converter import FORMATS
from valioop.typeshift.parsers import parse

FIXTURES = Path(__file__).parent / "fixtures"
FIXTURE_FILES = {
    "json": FIXTURES / "sample.json",
    "yaml": FIXTURES / "sample.yaml",
    "toml": FIXTURES / "sample.toml",
    "csv": FIXTURES / "sample.csv",
    "xml": FIXTURES / "sample.xml",
}


def _fixture_text(fmt: str) -> str:
    return FIXTURE_FILES[fmt].read_text(encoding="utf-8")


# -- the 20 format-pair combinations -----------------------------------------


@pytest.mark.parametrize(
    ("from_fmt", "to_fmt"),
    [(a, b) for a, b in itertools.product(FORMATS, FORMATS) if a != b],
)
def test_all_format_pairs_convert(from_fmt: str, to_fmt: str) -> None:
    """Every from->to pair (5x4 = 20) produces re-parseable, non-empty output."""
    source = _fixture_text(from_fmt)
    output = convert(source, from_fmt, to_fmt)

    assert output.strip(), f"{from_fmt}->{to_fmt} produced empty output"
    # The output must itself be valid in the target format.
    reparsed = parse(output, to_fmt)
    assert reparsed is not None


def test_twenty_pairs_are_actually_covered() -> None:
    pairs = [(a, b) for a, b in itertools.product(FORMATS, FORMATS) if a != b]
    assert len(pairs) == 20


# -- round-trip fidelity (A -> B -> A) ---------------------------------------


@pytest.mark.parametrize("other", ["yaml", "toml"])
def test_roundtrip_json_via_typed_format(other: str) -> None:
    """JSON survives a trip through formats that preserve scalar types."""
    original = _fixture_text("json")
    data = parse(original, "json")

    intermediate = convert(original, "json", other)
    back = convert(intermediate, other, "json")

    assert parse(back, "json") == data


def test_roundtrip_yaml_via_json() -> None:
    data = parse(_fixture_text("yaml"), "yaml")
    intermediate = convert(_fixture_text("yaml"), "yaml", "json")
    back = convert(intermediate, "json", "yaml")
    assert parse(back, "yaml") == data


def test_roundtrip_csv_via_json() -> None:
    """Tabular CSV data round-trips through JSON (string-valued cells)."""
    data = parse(_fixture_text("csv"), "csv")
    intermediate = convert(_fixture_text("csv"), "csv", "json")
    back = convert(intermediate, "json", "csv")
    assert parse(back, "csv") == data


def test_roundtrip_xml_via_json() -> None:
    """XML structure round-trips through JSON unchanged."""
    data = parse(_fixture_text("xml"), "xml")
    intermediate = convert(_fixture_text("xml"), "xml", "json")
    back = convert(intermediate, "json", "xml")
    assert parse(back, "xml") == data


# -- formatting options ------------------------------------------------------


def test_sort_keys_orders_json_output() -> None:
    out = convert(_fixture_text("json"), "json", "json", sort_keys=True)
    keys = list(parse(out, "json").keys())
    assert keys == sorted(keys)


def test_indent_is_respected_in_json() -> None:
    out = convert('{"a": {"b": 1}}', "json", "json", indent=4)
    assert "\n    \"a\"" in out


# -- JSON Schema validation --------------------------------------------------


def test_schema_validation_passes() -> None:
    schema = {"type": "object", "required": ["service"]}
    # Should not raise.
    convert(_fixture_text("json"), "json", "yaml", schema=schema)


def test_schema_validation_failure_raises() -> None:
    schema = {"type": "object", "required": ["missing_field"]}
    with pytest.raises(ValueError, match="Schema validation failed"):
        convert(_fixture_text("json"), "json", "yaml", schema=schema)


# -- DataResult contract -----------------------------------------------------


def test_convert_to_result_returns_dataresult() -> None:
    output, result = convert_to_result(_fixture_text("csv"), "csv", "json")
    assert isinstance(result, DataResult)
    assert result.format == "json"
    assert result.row_count == 3
    assert len(result.records) == 3
    assert result.records[0]["name"] == "Ada"
    assert output.strip()


def test_convert_to_result_wraps_top_level_mapping_as_single_record() -> None:
    _, result = convert_to_result(_fixture_text("json"), "json", "yaml")
    assert result.row_count == 1
    assert result.records[0]["service"] == "valioop"


# -- CLI: stdin/stdout piping ------------------------------------------------


def test_cli_stdin_to_stdout() -> None:
    runner = CliRunner()
    result = runner.invoke(
        main,
        ["-", "--from", "json", "--to", "yaml"],
        input='{"name": "Ada", "active": true}',
    )
    assert result.exit_code == 0, result.output
    assert "name: Ada" in result.output
    assert "active: true" in result.output


def test_cli_strips_utf8_bom_on_stdin() -> None:
    """A UTF-8 BOM (prepended by Windows pipes/editors) is tolerated."""
    runner = CliRunner()
    result = runner.invoke(
        main, ["-", "--from", "json", "--to", "yaml"], input='﻿{"k": "v"}'
    )
    assert result.exit_code == 0, result.output
    assert "k: v" in result.output


def test_cli_reads_file_and_detects_format(tmp_path: Path) -> None:
    src = tmp_path / "in.json"
    src.write_text('{"k": "v"}', encoding="utf-8")
    runner = CliRunner()
    result = runner.invoke(main, [str(src), "--to", "yaml"])
    assert result.exit_code == 0, result.output
    assert "k: v" in result.output


def test_cli_writes_to_output_file(tmp_path: Path) -> None:
    src = tmp_path / "in.yaml"
    src.write_text("k: v\n", encoding="utf-8")
    dst = tmp_path / "out.json"
    runner = CliRunner()
    result = runner.invoke(main, [str(src), "--to", "json", "-o", str(dst)])
    assert result.exit_code == 0, result.output
    assert parse(dst.read_text(encoding="utf-8"), "json") == {"k": "v"}


def test_cli_stdin_without_from_errors() -> None:
    runner = CliRunner()
    result = runner.invoke(main, ["-", "--to", "yaml"], input="{}")
    assert result.exit_code != 0
    assert "Could not detect input format" in result.output


def test_cli_respects_valioop_toml_config(tmp_path: Path, monkeypatch) -> None:
    (tmp_path / "valioop.toml").write_text(
        "[typeshift]\nsort_keys = true\n", encoding="utf-8"
    )
    monkeypatch.chdir(tmp_path)
    runner = CliRunner()
    result = runner.invoke(
        main, ["-", "--from", "json", "--to", "json"], input='{"b": 1, "a": 2}'
    )
    assert result.exit_code == 0, result.output
    assert list(parse(result.output, "json").keys()) == ["a", "b"]


# -- adapter + registry ------------------------------------------------------


def test_adapter_run_returns_tool_result(tmp_path: Path) -> None:
    out = tmp_path / "out.yaml"
    adapter = TypeshiftAdapter()
    result = adapter.run(
        {
            "input_text": '{"service": "valioop"}',
            "from": "json",
            "to": "yaml",
            "output": str(out),
        }
    )
    assert result.tool == "typeshift"
    assert result.phase is Phase.TWO
    assert result.status is Status.OK
    assert isinstance(result.payload, DataResult)
    assert "service: valioop" in out.read_text(encoding="utf-8")
    assert result.metadata["output_path"] == str(out)


def test_adapter_missing_to_is_error() -> None:
    result = TypeshiftAdapter().run({"input_text": "{}", "from": "json"})
    assert result.status is Status.ERROR
    assert "to" in (result.error_message or "")


def test_adapter_infers_format_from_path(tmp_path: Path) -> None:
    src = tmp_path / "data.toml"
    src.write_text('name = "Ada"\n', encoding="utf-8")
    result = TypeshiftAdapter().run({"input": str(src), "to": "json"})
    assert result.status is Status.OK
    assert result.payload.records[0]["name"] == "Ada"


def test_adapter_schema_failure_is_error(tmp_path: Path) -> None:
    schema = tmp_path / "schema.json"
    schema.write_text('{"type": "object", "required": ["nope"]}', encoding="utf-8")
    result = TypeshiftAdapter().run(
        {"input_text": "{}", "from": "json", "to": "yaml", "schema_file": str(schema)}
    )
    assert result.status is Status.ERROR
    assert "Schema validation failed" in (result.error_message or "")


def test_get_adapter_is_registerable_in_core_registry() -> None:
    """The factory yields an instance the core registry accepts (not a class)."""
    from valioop.core.registry import AdapterRegistry

    reg = AdapterRegistry()
    reg.register("typeshift", get_adapter())
    assert reg.is_registered("typeshift")

    result = reg.run_tool(
        "typeshift", {"input_text": '{"a": 1}', "from": "json", "to": "yaml"}
    )
    assert result.status is Status.OK
    assert "a: 1" in result.metadata["output"]
