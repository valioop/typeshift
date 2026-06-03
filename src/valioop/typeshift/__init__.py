"""valioop-typeshift — a pipe-friendly universal data format converter.

Converts between JSON, YAML, TOML, CSV, and XML. Part of the ValiOOP Phase TWO
tooling: it reads any supported format into a plain Python structure and writes
that structure back out as any other supported format.
"""

from __future__ import annotations

__version__ = "1.0.0"

from valioop.typeshift.converter import FORMATS, convert, convert_to_result

__all__ = ["FORMATS", "__version__", "convert", "convert_to_result"]
