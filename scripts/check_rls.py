"""PRD 8.1 / 18.3: every table outside the named platform tables has tenant_id, RLS
enabled AND forced, and a policy; and the app role cannot bypass RLS.

Runs the database-level checks in services/api/tests/test_rls.py against a fresh
Postgres container (migrations applied from scratch), so a new table without RLS fails.
"""

from __future__ import annotations

import subprocess
import sys

from _walk import ROOT

API = ROOT / "services" / "api"


def main() -> int:
    cmd = [
        "uv", "run", "pytest", "-q", "-p", "no:cacheprovider", "tests/test_rls.py",
        "-k", "forced_rls or cannot_bypass",
    ]
    code = subprocess.call(cmd, cwd=API)  # noqa: S603 - fixed argv
    print(f"rls check: {'ok' if code == 0 else 'FAILED'}")
    return code


if __name__ == "__main__":
    sys.exit(main())
