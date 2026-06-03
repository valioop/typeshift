"""Click-based command line interface for typeshift.

Designed to be pipe-friendly: input and output both accept ``-`` for stdin and
stdout, formats are auto-detected from file extensions where possible, and
formatting defaults are read from ``valioop.toml [typeshift]`` so a project can
standardize indentation and key ordering across conversions.

Examples::

    typeshift input.yaml --to json
    cat data.json | typeshift - --from json --to yaml > output.yaml
"""

from __future__ import annotations

import json
import sys
import tomllib
from pathlib import Path
from typing import Any

import click

from valioop.typeshift import __version__
from valioop.typeshift.converter import FORMATS, convert
from valioop.typeshift.parsers import detect_format

CONFIG_FILE = "valioop.toml"


def _load_config(start: Path | None = None) -> dict[str, Any]:
    """Load the ``[typeshift]`` table from the nearest ``valioop.toml``."""
    here = (start or Path.cwd()).resolve()
    for directory in (here, *here.parents):
        candidate = directory / CONFIG_FILE
        if candidate.is_file():
            with candidate.open("rb") as handle:
                data = tomllib.load(handle)
            section = data.get("typeshift", {})
            return section if isinstance(section, dict) else {}
    return {}


def _read_source(input_arg: str) -> tuple[str, str | None]:
    """Return (text, path) for an input argument; ``-`` reads stdin.

    Both stdin and files are read as bytes and decoded with ``utf-8-sig`` so a
    leading BOM is dropped regardless of the console's locale encoding (on
    Windows, stdin would otherwise decode the BOM as cp1252 mojibake).
    """
    if input_arg == "-":
        return sys.stdin.buffer.read().decode("utf-8-sig"), None
    return Path(input_arg).read_bytes().decode("utf-8-sig"), input_arg


def _write_sink(output_arg: str, text: str) -> None:
    """Write ``text`` to a path, or stdout when ``output_arg`` is ``-``."""
    if output_arg == "-":
        sys.stdout.write(text)
    else:
        Path(output_arg).write_text(text, encoding="utf-8")


@click.command(context_settings={"help_option_names": ["-h", "--help"]})
@click.argument("input_arg", metavar="INPUT")
@click.option("--from", "from_fmt", type=click.Choice(FORMATS), help="Source format.")
@click.option("--to", "to_fmt", type=click.Choice(FORMATS), required=True, help="Target format.")
@click.option("-o", "--output", "output_arg", default="-", help="Output path, or - for stdout.")
@click.option("--indent", type=int, default=None, help="Indentation width (overrides config).")
@click.option("--sort-keys/--no-sort-keys", default=None, help="Sort mapping keys in output.")
@click.option("--strict/--no-strict", default=None, help="Promote conversion warnings to errors.")
@click.option(
    "--schema",
    "schema_file",
    type=click.Path(exists=True, dir_okay=False),
    help="JSON Schema file to validate the input against.",
)
@click.version_option(__version__, prog_name="typeshift")
def main(
    input_arg: str,
    from_fmt: str | None,
    to_fmt: str,
    output_arg: str,
    indent: int | None,
    sort_keys: bool | None,
    strict: bool | None,
    schema_file: str | None,
) -> None:
    """Convert INPUT between data formats. Use - for stdin."""
    config = _load_config()

    text, input_path = _read_source(input_arg)

    if from_fmt is None and input_path is not None:
        from_fmt = detect_format(input_path)
    if from_fmt is None:
        raise click.UsageError(
            "Could not detect input format. Pass --from explicitly (reading from stdin "
            "or an unrecognized extension)."
        )

    # CLI flags win over valioop.toml [typeshift]; config supplies the defaults.
    eff_indent = indent if indent is not None else int(config.get("indent", 2))
    eff_sort = sort_keys if sort_keys is not None else bool(config.get("sort_keys", False))
    # ``strict`` reserves room for future lossy-conversion warnings; resolved
    # here for parity with the config schema even though convert() is strict by
    # default about hard errors (bad formats, schema failures).
    eff_strict = strict if strict is not None else bool(config.get("strict", False))
    _ = eff_strict

    schema = None
    if schema_file:
        schema = json.loads(Path(schema_file).read_text(encoding="utf-8"))

    try:
        output = convert(
            text,
            from_fmt,
            to_fmt,
            indent=eff_indent,
            sort_keys=eff_sort,
            schema=schema,
        )
    except ValueError as exc:
        # ``strict`` reserves room for future lossy-conversion warnings; today a
        # ValueError (bad format or schema failure) is always surfaced.
        raise click.ClickException(str(exc)) from exc

    _write_sink(output_arg, output)


if __name__ == "__main__":
    main()
