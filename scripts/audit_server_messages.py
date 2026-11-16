"""Every user-facing server error must use a catalog code (PRD 0.3).

Fails on:
  - any HTTPException(...) carrying a `detail` (free text would leak to users)
  - AppError("CODE") where CODE is not a literal key in MESSAGES
"""

from __future__ import annotations

import ast
import sys

from _walk import ROOT

API = ROOT / "services" / "api" / "app"


def _catalog_keys() -> set[str]:
    tree = ast.parse((API / "core" / "messages.py").read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.AnnAssign) and getattr(node.target, "id", "") == "MESSAGES":
            assert isinstance(node.value, ast.Dict)
            return {k.value for k in node.value.keys if isinstance(k, ast.Constant)}
    raise SystemExit("MESSAGES not found")


def main() -> int:
    keys = _catalog_keys()
    problems: list[str] = []
    for path in API.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            name = getattr(node.func, "id", None) or getattr(node.func, "attr", None)
            where = f"{path.relative_to(ROOT).as_posix()}:{node.lineno}"
            if name == "HTTPException" and (len(node.args) > 1 or any(
                kw.arg == "detail" for kw in node.keywords
            )):
                problems.append(f"{where}: HTTPException with detail; raise AppError(code)")
            if name == "AppError":
                first = node.args[0] if node.args else None
                if not (isinstance(first, ast.Constant) and first.value in keys):
                    problems.append(f"{where}: AppError code must be a literal catalog key")
    for p in problems:
        print(p)
    print(f"server messages audit: {len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
