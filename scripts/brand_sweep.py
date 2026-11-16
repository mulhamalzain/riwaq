"""Fail if any competitor name appears in the repo (PRD 2.1). docs/research/ is excluded.

Patterns are stored base64-encoded so this file does not trip its own check.
"""

from __future__ import annotations

import base64
import re
import sys

from _walk import ROOT, iter_files

_ENCODED = "dHdsbXzYqtmI2YTZhXzYqtmI2YTZkdmFfHRhd2xtfGZvb2RpY3N82YHZiNiv2YPYs3xyZXdhYXzYsdmI2KfYoQ=="
PATTERN = re.compile(base64.b64decode(_ENCODED).decode("utf-8"), re.IGNORECASE)


def main() -> int:
    hits = 0
    for path in iter_files(skip_rel=("docs/research/",)):
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for n, line in enumerate(text.splitlines(), 1):
            if PATTERN.search(line):
                hits += 1
                print(f"{path.relative_to(ROOT).as_posix()}:{n}")
    print(f"brand sweep: {hits} hit(s)")
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main())
