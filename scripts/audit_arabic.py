"""Fail on visible Latin text outside the allowlist (PRD 0).

Scans:
  - apps/*/src/i18n/ar.json values
  - built HTML in apps/*/dist (text nodes + aria-label/placeholder/alt/title/content)
  - apps/*/public/*.webmanifest (name, short_name, description)
  - the server message catalog (services/api/app/core/messages.py)
Runtime text rendered by JS is covered by e2e/arabic.spec.ts.
"""

from __future__ import annotations

import ast
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

from _walk import ROOT

ALLOW = [
    "Apple Wallet", "Google Wallet", "Apple Pay", "05xxxxxxxx", "SKU", "QR", "PDF", "Excel",
    "CSV", "PIN",
]
PLACEHOLDER = re.compile(r"\{[^}]*\}")
LATIN = re.compile(r"[A-Za-z]{2,}")
VISIBLE_ATTRS = {"aria-label", "placeholder", "alt", "title"}


def violations(text: str) -> list[str]:
    cleaned = PLACEHOLDER.sub("", text)
    for word in ALLOW:
        cleaned = cleaned.replace(word, "")
    return LATIN.findall(cleaned)


class _Visible(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.found: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in ("script", "style"):
            self._skip += 1
        d = dict(attrs)
        for key, val in d.items():
            if val and key in VISIBLE_ATTRS:
                self.found.append(val)
        if tag == "meta" and d.get("name") in ("description",) and d.get("content"):
            self.found.append(d["content"] or "")
        if tag == "meta" and d.get("property") in ("og:description", "og:title") and d.get("content"):
            self.found.append(d["content"] or "")

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style") and self._skip:
            self._skip -= 1

    def handle_data(self, data: str) -> None:
        if not self._skip and data.strip():
            self.found.append(data)


def _walk_json(node: object, path: str, out: list[tuple[str, str]]) -> None:
    if isinstance(node, dict):
        for k, v in node.items():
            _walk_json(v, f"{path}.{k}" if path else k, out)
    elif isinstance(node, str):
        out.append((path, node))


def main() -> int:
    problems: list[str] = []

    for ar in ROOT.glob("apps/*/src/i18n/ar.json"):
        strings: list[tuple[str, str]] = []
        _walk_json(json.loads(ar.read_text(encoding="utf-8")), "", strings)
        for key, val in strings:
            if bad := violations(val):
                problems.append(f"{ar.relative_to(ROOT).as_posix()} [{key}]: {bad}")

    for html in ROOT.glob("apps/*/dist/**/*.html"):
        parser = _Visible()
        parser.feed(html.read_text(encoding="utf-8"))
        for val in parser.found:
            if bad := violations(val):
                problems.append(f"{html.relative_to(ROOT).as_posix()}: {bad} in {val[:60]!r}")

    manifests = list(ROOT.glob("apps/*/public/*.webmanifest")) + list(ROOT.glob("apps/*/dist/*.webmanifest"))
    for manifest in manifests:
        data = json.loads(manifest.read_text(encoding="utf-8"))
        for key in ("name", "short_name", "description"):
            if bad := violations(str(data.get(key, ""))):
                problems.append(f"{manifest.relative_to(ROOT).as_posix()} [{key}]: {bad}")

    catalog = ROOT / "services/api/app/core/messages.py"
    tree = ast.parse(catalog.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Dict):
            for v in node.values:
                if isinstance(v, ast.Constant) and isinstance(v.value, str):
                    if bad := violations(v.value):
                        problems.append(f"messages.py line {v.lineno}: {bad}")

    for p in problems:
        print(p)
    print(f"arabic audit: {len(problems)} violation(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
