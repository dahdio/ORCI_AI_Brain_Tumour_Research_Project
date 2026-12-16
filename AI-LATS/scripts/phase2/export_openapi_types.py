"""Export FastAPI OpenAPI 3.1 schema to JSON and TypeScript contract definitions."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "packages" / "python"))
sys.path.insert(0, str(REPO_ROOT / "services" / "api"))

from api_app.main import app  # noqa: E402


def _schema_to_ts(schema: dict[str, Any]) -> str:
    if "$ref" in schema:
        return schema["$ref"].split("/")[-1]
    if "anyOf" in schema:
        return " | ".join(_schema_to_ts(sub) for sub in schema["anyOf"])
    if "enum" in schema:
        return " | ".join(json.dumps(v) for v in schema["enum"])
    t = schema.get("type")
    if t == "string":
        return "string"
    if t in ("integer", "number"):
        return "number"
    if t == "boolean":
        return "boolean"
    if t == "null":
        return "null"
    if t == "array":
        return f"Array<{_schema_to_ts(schema.get('items', {}))}>"
    if t == "object":
        return "Record<string, unknown>"
    return "unknown"


def generate() -> None:
    spec = app.openapi()

    openapi_out = REPO_ROOT / "docs" / "phase2" / "openapi_v1.json"
    openapi_out.parent.mkdir(parents=True, exist_ok=True)
    openapi_out.write_text(json.dumps(spec, indent=2), encoding="utf-8")

    lines = [
        "/*",
        " * AUTO-GENERATED from FastAPI OpenAPI 3.1 specification (AI-LATS v0.2.0).",
        " * Do NOT edit manually — regenerate with scripts/phase2/export_openapi_types.py",
        " */",
        "",
    ]

    schemas = spec.get("components", {}).get("schemas", {})
    for name in sorted(schemas.keys()):
        defn = schemas[name]
        props = defn.get("properties", {})
        required = set(defn.get("required", []))
        lines.append(f"export interface {name} {{")
        for prop_name, prop_schema in props.items():
            opt = "" if prop_name in required else "?"
            ts_type = _schema_to_ts(prop_schema)
            lines.append(f"  {prop_name}{opt}: {ts_type};")
        lines.append("}")
        lines.append("")

    ts_out = REPO_ROOT / "apps" / "web" / "src" / "types" / "api.generated.ts"
    ts_out.parent.mkdir(parents=True, exist_ok=True)
    ts_out.write_text("\n".join(lines), encoding="utf-8")
    print(f"Wrote {openapi_out}")
    print(f"Wrote {ts_out} ({len(schemas)} TypeScript interfaces)")


if __name__ == "__main__":
    generate()
