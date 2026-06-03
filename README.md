# valioop-typeshift

A pipe-friendly universal data format converter for the ValiOOP ecosystem.
Converts between **JSON, YAML, TOML, CSV, and XML** — all 20 directional pairs.

## Install

```bash
pip install valioop-typeshift
```

## CLI

`INPUT` and `--output/-o` both accept `-` for stdin/stdout. The source format is
auto-detected from the file extension, or set explicitly with `--from`.

```bash
# File in, format detected from extension, result to stdout
typeshift input.yaml --to json

# Classic pipe: stdin -> stdout
cat data.json | typeshift - --from json --to yaml > output.yaml

# Write to a file, sort keys, validate against a JSON Schema
typeshift config.toml --to json -o config.json --sort-keys --schema schema.json
```

### Options

| Option | Description |
| --- | --- |
| `--from {json,yaml,toml,csv,xml}` | Source format (inferred from path if omitted). |
| `--to {json,yaml,toml,csv,xml}` | Target format (**required**). |
| `-o, --output PATH` | Output path, or `-` for stdout (default). |
| `--indent N` | Indentation width. |
| `--sort-keys / --no-sort-keys` | Sort mapping keys in the output. |
| `--strict / --no-strict` | Promote conversion warnings to errors. |
| `--schema PATH` | JSON Schema to validate the input against. |

## Configuration

Formatting defaults are read from the nearest `valioop.toml`:

```toml
[typeshift]
indent = 2
sort_keys = false
strict = false
```

CLI flags always override the config file.

## Library

```python
from valioop.typeshift import convert, convert_to_result

yaml_text = convert(json_text, "json", "yaml", indent=2, sort_keys=True)

# Get a shared valioop-core DataResult alongside the output:
output, result = convert_to_result(csv_text, "csv", "json")
print(result.row_count, result.format)
```

## ValiOOP integration

typeshift registers a `TypeshiftAdapter` (Phase TWO) under the `valioop.tools`
entry-point group, so `valioop-core` discovers it automatically. The adapter's
`run(config)` returns a `ToolResult` whose payload is a `DataResult`.

> **Note:** the entry point targets the `get_adapter` factory rather than the
> class, because core's `runtime_checkable` `ToolAdapter` protocol would treat a
> bare class object as already-an-instance and call it incorrectly.

## Notes on lossy conversions

Some target formats cannot represent every structure faithfully:

- **CSV** is tabular: a list of records (or a single-key mapping wrapping a list)
  becomes rows; nested values are serialized as compact JSON strings.
- **TOML** and **XML** require a single root; non-mapping top levels are wrapped
  under a `root` key.

Round-trip fidelity (`A -> B -> A`) holds for type-preserving pairs such as
JSON↔YAML and JSON↔TOML.
