"""PRD 8.4 / 18.3: every API route declares public / authenticated / member / permission.
Prints the access table and fails if any route has no access dependency."""

from __future__ import annotations

import subprocess
import sys

from _walk import ROOT

API = ROOT / "services" / "api"

SNIPPET = """
from app.core.route_audit import route_access_table, routes_without_access
from app.main import create_app
app = create_app()
for m, p, a in route_access_table(app):
    print(f"{m:7} {p:40} {a}")
missing = routes_without_access(app)
for r in missing:
    print("MISSING ACCESS:", r)
print(f"permissions check: {len(missing)} route(s) without access level")
raise SystemExit(1 if missing else 0)
"""


def main() -> int:
    return subprocess.call(["uv", "run", "python", "-c", SNIPPET], cwd=API)  # noqa: S603


if __name__ == "__main__":
    sys.exit(main())
