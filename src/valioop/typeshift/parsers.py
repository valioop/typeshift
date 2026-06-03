"""Parsers: read a serialized document of a given format into Python data.

Each parser takes the raw text of a document and returns a plain Python object
(``dict``, ``list``, or scalar). The functions here are deliberately format-pure:
they do no normalization beyond what the underlying library performs, leaving
policy decisions (wrapping, tabularizing) to :mod:`valioop.typeshift.converter`.
"""

from __future__ import annotations

import csv
import io
import json
import tomllib
from typing import Any

import xmltodict
import yaml

__all__ = ["EXTENSIONS", "detect_format", "parse"]

# Map of file extension -> canonical format name.
EXTENSIONS: dict[str, str] = {
    ".json": "json",
    ".yaml": "yaml",
    ".yml": "yaml",
    ".toml": "toml",
    ".csv": "csv",
    ".xml": "xml",
}


def detect_format(path: str) -> str | None:
    """Infer the canonical format name from a file path's extension."""
    lowered = path.lower()
    for ext, fmt in EXTENSIONS.items():
        if lowered.endswith(ext):
            return fmt
    return None


def parse(text: str, fmt: str) -> Any:
    """Parse ``text`` of the given ``fmt`` into a Python object.

    Raises:
        ValueError: if ``fmt`` is not a supported format.
    """
    try:
        parser = _PARSERS[fmt]
    except KeyError:
        raise ValueError(f"Unsupported input format: {fmt!r}") from None
    # Tolerate a leading UTF-8 BOM, which stdin pipes and some editors prepend.
    if text.startswith("﻿"):
        text = text[1:]
    return parser(text)


def _parse_json(text: str) -> Any:
    return json.loads(text)


def _parse_yaml(text: str) -> Any:
    return yaml.safe_load(text)


def _parse_toml(text: str) -> Any:
    return tomllib.loads(text)


def _parse_csv(text: str) -> list[dict[str, Any]]:
    reader = csv.DictReader(io.StringIO(text))
    return [dict(row) for row in reader]


def _parse_xml(text: str) -> Any:
    # force_list is left at default; attributes are folded in with '@' prefixes.
    return xmltodict.parse(text)


_PARSERS = {
    "json": _parse_json,
    "yaml": _parse_yaml,
    "toml": _parse_toml,
    "csv": _parse_csv,
    "xml": _parse_xml,
}
