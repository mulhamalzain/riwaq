"""No raw colors or pixel sizes outside the token files (PRD 6.3, 18.3).

Scans apps/*/src and packages/ui/src (.ts, .tsx, .css). Colors must come from tokens
(Tailwind theme classes or var(--token)); sizes from the Tailwind scale or tokens.
Token definition files are exempt.
"""

from __future__ import annotations

import re
import sys

from _walk import ROOT

EXEMPT = {"packages/ui/src/tokens.css", "packages/ui/src/theme.css"}
SUFFIXES = {".ts", ".tsx", ".css"}

RULES = [
    ("raw hex color", re.compile(r"#[0-9a-fA-F]{3,8}\b")),
    ("raw rgb/hsl color", re.compile(r"\b(?:rgba?|hsla?|oklch)\(")),
    ("raw pixel size", re.compile(r"(?<![\w-])\d+(?:\.\d+)?px\b")),
]


def main() -> int:
    problems: list[str] = []
    bases = list(ROOT.glob("apps/*/src")) + [ROOT / "packages" / "ui" / "src"]
    for base in bases:
        for path in base.rglob("*"):
            rel = path.relative_to(ROOT).as_posix()
            if path.suffix not in SUFFIXES or rel in EXEMPT or ".test." in path.name:
                continue
            for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                for name, pattern in RULES:
                    if pattern.search(line):
                        problems.append(f"{rel}:{n}: {name}: {line.strip()[:90]}")
    for p in problems:
        print(p)
    print(f"token usage: {len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
