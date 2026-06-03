"""Converter: orchestrate parse -> (validate) -> write.

This is the heart of typeshift. It ties the format-pure parsers and writers
together, applies optional JSON Schema validation, and packages the result as a
shared :class:`valioop.core.contracts.DataResult` so the rest of the ecosystem
can consume it.
"""

from __future__ import annotations

from typing import Any

from valioop.core.contracts import DataResult

from valioop.typeshift import parsers, writers

__all__ = ["FORMATS", "convert", "convert_to_result", "validate_schema"]

# The canonical set of formats typeshift can read and write.
FORMATS: tuple[str, ...] = ("json", "yaml", "toml", "csv", "xml")


def convert(
    text: str,
    from_fmt: str,
    to_fmt: str,
    *,
    indent: int = 2,
    sort_keys: bool = False,
    schema: dict[str, Any] | None = None,
) -> str:
    """Convert document ``text`` from ``from_fmt`` to ``to_fmt``.

    Args:
        text: The raw source document.
        from_fmt: Source format (one of :data:`FORMATS`).
        to_fmt: Target format (one of :data:`FORMATS`).
        indent: Indentation width for the output.
        sort_keys: Whether to sort mapping keys in the output.
        schema: Optional parsed JSON Schema to validate the data against.

    Returns:
        The serialized document in ``to_fmt``.
    """
    _require_format(from_fmt, "input")
    _require_format(to_fmt, "output")
    data = parsers.parse(text, from_fmt)
    if schema is not None:
        validate_schema(data, schema)
    return writers.write(data, to_fmt, indent=indent, sort_keys=sort_keys)


def convert_to_result(
    text: str,
    from_fmt: str,
    to_fmt: str,
    *,
    indent: int = 2,
    sort_keys: bool = False,
    schema: dict[str, Any] | None = None,
    source: str | None = None,
    strict: bool = False,
) -> tuple[str, DataResult]:
    """Convert and also build a :class:`DataResult` describing the run.

    Returns a ``(output_text, DataResult)`` pair. The ``DataResult.records`` hold
    the parsed content (normalized to a tuple of mappings), ``format`` is the
    output format, and ``warnings`` capture any non-fatal issues. When ``strict``
    is True, warnings are promoted to exceptions.
    """
    _require_format(from_fmt, "input")
    _require_format(to_fmt, "output")

    data = parsers.parse(text, from_fmt)
    if schema is not None:
        validate_schema(data, schema)

    output = writers.write(data, to_fmt, indent=indent, sort_keys=sort_keys)

    records, warnings = _to_records(data)
    if strict and warnings:
        raise ValueError("; ".join(warnings))

    result = DataResult(
        records=records,
        source=source,
        row_count=len(records),
        format=to_fmt,
        warnings=warnings,
    )
    return output, result


def validate_schema(data: Any, schema: dict[str, Any]) -> None:
    """Validate ``data`` against a JSON Schema.

    Raises:
        ValueError: if the data does not conform to the schema.
    """
    import jsonschema

    try:
        jsonschema.validate(instance=data, schema=schema)
    except jsonschema.ValidationError as exc:
        raise ValueError(f"Schema validation failed: {exc.message}") from exc


def _to_records(data: Any) -> tuple[tuple[dict[str, Any], ...], tuple[str, ...]]:
    """Normalize parsed data into DataResult-shaped records.

    ``records`` must be a tuple of mappings. A top-level mapping becomes a single
    record; a list of mappings becomes one record each; anything else is wrapped
    and noted as a warning.
    """
    if isinstance(data, dict):
        return (data,), ()
    if isinstance(data, list):
        if all(isinstance(item, dict) for item in data):
            return tuple(data), ()
        return tuple({"value": item} for item in data), (
            "Non-mapping list items were wrapped as {'value': ...} records.",
        )
    return ({"value": data},), (
        "Top-level scalar was wrapped as a single {'value': ...} record.",
    )


def _require_format(fmt: str, role: str) -> None:
    if fmt not in FORMATS:
        raise ValueError(
            f"Unsupported {role} format: {fmt!r}. Expected one of {', '.join(FORMATS)}."
        )
