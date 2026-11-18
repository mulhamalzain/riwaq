"""Generate TypeScript and Pydantic types from packages/config-schema/tenant-config.schema.json
(PRD 9.1: one source of truth).

  python scripts/gen_config_types.py          # write both
  python scripts/gen_config_types.py --check  # exit 1 if either generated file is stale
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from _walk import ROOT

SCHEMA = ROOT / "packages" / "config-schema" / "tenant-config.schema.json"
TS_OUT = ROOT / "packages" / "config-schema" / "src" / "types.ts"
PY_OUT = ROOT / "services" / "api" / "app" / "config_engine" / "models.py"
HEADER = "GENERATED from packages/config-schema/tenant-config.schema.json by scripts/gen_config_types.py. Do not edit."


def _npx() -> str:
    return shutil.which("npx") or "npx"


def generate(ts_out: Path, py_out: Path) -> None:
    subprocess.run(  # noqa: S603 - fixed argv
        [
            _npx(), "--yes", "pnpm@9.15.9", "--filter", "@riwaq/config-schema", "exec", "json2ts",
            "--input", str(SCHEMA), "--output", str(ts_out),
            "--bannerComment", f"/* {HEADER} */", "--additionalProperties", "false",
            "--style.singleQuote", "--style.printWidth", "100",
        ],
        cwd=ROOT, check=True,
    )
    subprocess.run(  # noqa: S603 - fixed argv
        [
            "uv", "run", "datamodel-codegen",
            "--input", str(SCHEMA), "--input-file-type", "jsonschema",
            "--output", str(py_out),
            "--output-model-type", "pydantic_v2.BaseModel",
            "--target-python-version", "3.12",
            "--use-annotated", "--use-standard-collections", "--use-union-operator",
            "--field-constraints", "--enum-field-as-literal", "all",
            "--use-title-as-name", "--disable-timestamp", "--collapse-root-models", "--collapse-constrained-root-models-as-annotated",
            "--custom-file-header", f"# {HEADER}\n# ruff: noqa\n# mypy: ignore-errors",
        ],
        cwd=ROOT / "services" / "api", check=True,
    )


def main() -> int:
    if "--check" not in sys.argv:
        generate(TS_OUT, PY_OUT)
        print("wrote", TS_OUT.relative_to(ROOT).as_posix(), "and", PY_OUT.relative_to(ROOT).as_posix())
        return 0
    with tempfile.TemporaryDirectory() as tmp:
        ts_tmp, py_tmp = Path(tmp) / "types.ts", Path(tmp) / "models.py"
        generate(ts_tmp, py_tmp)
        stale = [
            out.relative_to(ROOT).as_posix()
            for out, fresh in ((TS_OUT, ts_tmp), (PY_OUT, py_tmp))
            if not out.exists() or out.read_text(encoding="utf-8") != fresh.read_text(encoding="utf-8")
        ]
    for path in stale:
        print(f"stale generated file: {path} (run python scripts/gen_config_types.py)")
    print(f"config types: {len(stale)} stale")
    return 1 if stale else 0


if __name__ == "__main__":
    sys.exit(main())
