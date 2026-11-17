"""WCAG AA contrast check over every text/background pair in packages/brand/tokens.json.

Text pairs need 4.5:1. Input borders and the focus ring need 3:1 (non-text UI).
Exit 1 on any failure.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOKENS = ROOT / "packages" / "brand" / "tokens.json"

TEXT_FG = ["text", "text-muted", "primary", "accent-text", "success", "warning", "danger", "info"]
TEXT_BG = ["bg", "surface", "surface-2"]
PAIRS_EXTRA = [("on-primary", "primary", 4.5), ("on-primary", "primary-pressed", 4.5),
               ("primary", "primary-tint", 4.5)]
UI_FG = ["border-input", "focus"]


def _lum(hex_color: str) -> float:
    h = hex_color.lstrip("#")
    chans = [int(h[i : i + 2], 16) / 255 for i in (0, 2, 4)]
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in chans]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def ratio(a: str, b: str) -> float:
    la, lb = sorted((_lum(a), _lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def check(mode: str, t: dict[str, str]) -> list[str]:
    fails: list[str] = []
    pairs: list[tuple[str, str, float]] = []
    pairs += [(fg, bg, 4.5) for fg in TEXT_FG for bg in TEXT_BG]
    pairs += PAIRS_EXTRA
    pairs += [(fg, bg, 3.0) for fg in UI_FG for bg in TEXT_BG]
    for fg, bg, need in pairs:
        if fg not in t or bg not in t:
            continue
        r = ratio(t[fg], t[bg])
        status = "ok  " if r >= need else "FAIL"
        print(f"{status} {mode:5} {fg:14} on {bg:15} {r:5.2f} (need {need})")
        if r < need:
            fails.append(f"{mode}:{fg}/{bg}")
    return fails


def main() -> int:
    data = json.loads(TOKENS.read_text(encoding="utf-8"))
    # A token missing in dark silently inherits its light value, so require parity.
    missing = sorted(set(data["light"]) - set(data["dark"]))
    for key in missing:
        print(f"FAIL dark   missing token: {key}")
    fails = [f"dark:missing:{k}" for k in missing]
    fails += check("light", data["light"]) + check("dark", data["dark"])
    print(f"\n{len(fails)} failure(s)")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
