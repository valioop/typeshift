"""ToolAdapter implementation that plugs typeshift into valioop-core.

The adapter is discovered through the ``valioop.tools`` entry-point group and
is invoked with a plain ``config`` mapping. It performs one conversion and
returns a :class:`~valioop.core.contracts.ToolResult` whose payload is a
:class:`~valioop.core.contracts.DataResult`.

Recognized config keys (all optional unless noted):

* ``input`` / ``input_path`` — path to the source document.
* ``input_text`` — raw source text (used instead of reading a file).
* ``from`` — source format; inferred from the input path extension if omitted.
* ``to`` — target format (**required**).
* ``output`` / ``output_path`` — where to write the result; if omitted the
  serialized output is returned in the result payload's metadata only.
* ``indent`` (int), ``sort_keys`` (bool), ``strict`` (bool) — formatting policy,
  typically sourced from ``valioop.toml [typeshift]``.
* ``schema_file`` — path to a JSON Schema document for validation.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from valioop.core.contracts import (
    DataResult,
    Finding,
    Phase,
    Severity,
    Status,
    ToolResult,
)

from valioop.typeshift import __version__, parsers
from valioop.typeshift.converter import convert_to_result


class TypeshiftAdapter:
    """Adapter exposing typeshift's conversion as a ValiOOP Phase TWO tool."""

    name = "typeshift"

    def run(self, config: dict[str, Any]) -> ToolResult:
        """Run a single conversion described by ``config``."""
        try:
            return self._run(config)
        except Exception as exc:  # surfaced as a clean ERROR ToolResult
            return ToolResult(
                tool=self.name,
                phase=Phase.TWO,
                status=Status.ERROR,
                version=__version__,
                error_message=f"{type(exc).__name__}: {exc}",
                findings=(Finding(severity=Severity.ERROR, message=str(exc), source=self.name),),
            )

    # -- internals -------------------------------------------------------

    def _run(self, config: dict[str, Any]) -> ToolResult:
        input_path = config.get("input") or config.get("input_path")
        text, source = self._read_input(config, input_path)

        from_fmt = config.get("from") or self._infer_from(input_path)
        if from_fmt is None:
            raise ValueError(
                "Could not determine input format: pass 'from' or a recognizable input path."
            )
        to_fmt = config.get("to")
        if to_fmt is None:
            raise ValueError("Missing required 'to' (target format) in config.")

        schema = self._load_schema(config.get("schema_file"))

        output, result = convert_to_result(
            text,
            from_fmt,
            to_fmt,
            indent=int(config.get("indent", 2)),
            sort_keys=bool(config.get("sort_keys", False)),
            strict=bool(config.get("strict", False)),
            schema=schema,
            source=source,
        )

        output_path = config.get("output") or config.get("output_path")
        wrote_to = self._write_output(output, output_path)

        metadata: dict[str, Any] = {
            "from": from_fmt,
            "to": to_fmt,
            "bytes": len(output.encode("utf-8")),
        }
        if wrote_to is not None:
            metadata["output_path"] = wrote_to
        else:
            metadata["output"] = output

        findings = tuple(
            Finding(severity=Severity.WARN, message=w, source=self.name)
            for w in result.warnings
        )
        status = Status.WARN if findings else Status.OK
        return ToolResult(
            tool=self.name,
            phase=Phase.TWO,
            status=status,
            version=__version__,
            payload=result,
            findings=findings,
            metadata=metadata,
        )

    @staticmethod
    def _read_input(config: dict[str, Any], input_path: str | None) -> tuple[str, str | None]:
        if "input_text" in config:
            return str(config["input_text"]), config.get("source")
        if input_path:
            return Path(input_path).read_bytes().decode("utf-8-sig"), input_path
        raise ValueError("No input provided: set 'input', 'input_path', or 'input_text'.")

    @staticmethod
    def _infer_from(input_path: str | None) -> str | None:
        return parsers.detect_format(input_path) if input_path else None

    @staticmethod
    def _load_schema(schema_file: str | None) -> dict[str, Any] | None:
        if not schema_file:
            return None
        return json.loads(Path(schema_file).read_text(encoding="utf-8"))

    @staticmethod
    def _write_output(output: str, output_path: str | None) -> str | None:
        if not output_path:
            return None
        Path(output_path).write_text(output, encoding="utf-8")
        return output_path


def get_adapter() -> TypeshiftAdapter:
    """Entry-point factory returning a ready adapter instance."""
    return TypeshiftAdapter()
