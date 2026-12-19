"""Every third-party module imported under app/ must be a runtime dependency, not dev-only.
Found 2026-11-20: app/ai/provider.py imported httpx, which existed only in the dev group,
so the production image could not import the assistant."""

from __future__ import annotations

import ast
import sys
import tomllib
from pathlib import Path

API = Path(__file__).resolve().parents[1]
DIST_TO_MODULE = {
    "pyjwt": "jwt",
    "argon2-cffi": "argon2",
    "uvicorn": "uvicorn",
    "pillow": "PIL",
    "fpdf2": "fpdf",
    "python-bidi": "bidi",
}


def _runtime_modules() -> set[str]:
    deps = tomllib.loads((API / "pyproject.toml").read_text(encoding="utf-8"))["project"][
        "dependencies"
    ]
    names = set()
    for dep in deps:
        dist = dep.split("[")[0].split(">")[0].split("=")[0].split("<")[0].strip().lower()
        names.add(DIST_TO_MODULE.get(dist, dist.replace("-", "_")))
    return names


def test_app_imports_only_runtime_dependencies() -> None:
    # starlette / pydantic_core ship with fastapi / pydantic (always installed with them)
    transitive = {"typing_extensions", "starlette", "pydantic_core"}
    allowed = _runtime_modules() | set(sys.stdlib_module_names) | {"app"} | transitive
    missing: set[str] = set()
    for path in (API / "app").rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                roots = [a.name.split(".")[0] for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                roots = [node.module.split(".")[0]]
            else:
                continue
            missing |= {r for r in roots if r not in allowed}
    assert missing == set()
