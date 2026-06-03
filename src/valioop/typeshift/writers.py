"""Writers: serialize a Python object into a document of a given format.

Where a target format cannot represent an arbitrary Python structure directly
(CSV needs rows; TOML and XML need a single mapping/root), the writer applies a
small, predictable normalization so that *any* parsed input can still be emitted.
These normalizations are documented on each writer.
"""

from __future__ import annotations

import csv
import io
import json
from typing import Any

import tomli_w
import xmltodict
import yaml

__all__ = ["write"]

# Used when a format needs a single root/wrapper key but the data has none.
DEFAULT_ROOT = "root"
# Used when XML must wrap a sequence of items.
DEFAULT_ITEM = "item"


def write(data: Any, fmt: str, *, indent: int = 2, sort_keys: bool = False) -> str:
    """Serialize ``data`` to a string in the given ``fmt``.

    Raises:
        ValueError: if ``fmt`` is not a supported format.
    """
    try:
        writer = _WRITERS[fmt]
    except KeyError:
        raise ValueError(f"Unsupported output format: {fmt!r}") from None
    return writer(data, indent=indent, sort_keys=sort_keys)


def _write_json(data: Any, *, indent: int, sort_keys: bool) -> str:
    text = json.dumps(data, indent=indent, sort_keys=sort_keys, ensure_ascii=False)
    return text + "\n"


def _write_yaml(data: Any, *, indent: int, sort_keys: bool) -> str:
    return yaml.safe_dump(
        data,
        indent=indent,
        sort_keys=sort_keys,
        default_flow_style=False,
        allow_unicode=True,
    )


def _write_toml(data: Any, *, indent: int, sort_keys: bool) -> str:
    # TOML documents are tables; a non-mapping top level is wrapped.
    table = data if isinstance(data, dict) else {DEFAULT_ROOT: data}
    if sort_keys and isinstance(table, dict):
        table = _sort_mapping(table)
    buffer = io.BytesIO()
    tomli_w.dump(table, buffer)
    return buffer.getvalue().decode("utf-8")


def _write_csv(data: Any, *, indent: int, sort_keys: bool) -> str:
    rows = _to_rows(data)
    fieldnames: list[str] = []
    for row in rows:
        for key in row:
            if key not in fieldnames:
                fieldnames.append(key)
    if sort_keys:
        fieldnames.sort()

    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=fieldnames, extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        writer.writerow({k: _csv_scalar(row.get(k, "")) for k in fieldnames})
    return buffer.getvalue()


def _write_xml(data: Any, *, indent: int, sort_keys: bool) -> str:
    document = _to_xml_document(data)
    if sort_keys:
        document = _sort_mapping(document)
    pretty = indent > 0
    return xmltodict.unparse(
        document,
        pretty=pretty,
        indent=" " * indent if pretty else "\t",
    )


# -- normalization helpers ----------------------------------------------------


def _to_rows(data: Any) -> list[dict[str, Any]]:
    """Coerce arbitrary data into a list of row mappings for CSV output."""
    if isinstance(data, list):
        return [_as_row(item) for item in data]
    if isinstance(data, dict):
        # A dict wrapping a single list (e.g. {"users": [...]}) is unwrapped so
        # the natural table is emitted instead of one row of nested JSON.
        if len(data) == 1:
            (only_value,) = data.values()
            if isinstance(only_value, list):
                return [_as_row(item) for item in only_value]
        return [_as_row(data)]
    return [{"value": data}]


def _as_row(item: Any) -> dict[str, Any]:
    if isinstance(item, dict):
        return item
    return {"value": item}


def _csv_scalar(value: Any) -> Any:
    """Render a cell value; complex values become compact JSON strings."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return value


def _to_xml_document(data: Any) -> dict[str, Any]:
    """Coerce data into a single-root mapping that xmltodict can emit."""
    if isinstance(data, dict):
        if len(data) == 1:
            return data
        return {DEFAULT_ROOT: data}
    if isinstance(data, list):
        return {DEFAULT_ROOT: {DEFAULT_ITEM: data}}
    return {DEFAULT_ROOT: data}


def _sort_mapping(value: Any) -> Any:
    """Recursively sort mapping keys (used when ``sort_keys`` is set)."""
    if isinstance(value, dict):
        return {k: _sort_mapping(value[k]) for k in sorted(value)}
    if isinstance(value, list):
        return [_sort_mapping(item) for item in value]
    return value


_WRITERS = {
    "json": _write_json,
    "yaml": _write_yaml,
    "toml": _write_toml,
    "csv": _write_csv,
    "xml": _write_xml,
}
