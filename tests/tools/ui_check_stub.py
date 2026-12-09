#!/usr/bin/env python3
"""Test double for the external ui-check gate (_SHARED/skills/ui-check/scripts/ui_check.py).

The real gate is an external multi-module tool that is not part of this repo, so the
test suite stands in with this single-file double implementing the one rule the
gallery validator relies on: rule/color-raw — a raw hex colour in a declaration
that is not a custom-property (--*) token definition. Same CLI shape as the real
tool: `ui_check_stub.py TARGET --strict --json`; exit 0 clean, 1 findings JSON.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

_HEX = re.compile(r"#[0-9a-fA-F]{3,8}\b")
_DECL = re.compile(r"([A-Za-z-]+)\s*:\s*([^;}]+)")
_AT_HEADER = re.compile(r"@[a-z-]+[^{]*\{")  # @media (prefers-color-scheme: dark) { …


def findings_for(text: str, path: str) -> list[dict]:
    """Raw hex colours outside custom-property definitions (pure: text in, findings out)."""
    out = []
    # Drop at-rule headers first: their parentheses must not make the whole following
    # block look like one declaration value (the real gate parses CSS block by block).
    text = _AT_HEADER.sub("{", text)
    for m in _DECL.finditer(text):
        prop, value = m.group(1).lower(), m.group(2)
        if prop.startswith("--"):
            continue  # token definition: literals are the point
        for hx in _HEX.finditer(value):
            out.append({"path": path, "line": text.count("\n", 0, m.start(2) + hx.start()) + 1,
                        "rule": "rule/color-raw", "literal": hx.group(0), "severity": "blocking"})
    return out


def main(argv: list[str]) -> int:
    if not argv or not Path(argv[0]).is_file():
        print("stub: no target", file=sys.stderr)
        return 2
    text = Path(argv[0]).read_text(encoding="utf-8", errors="replace")
    found = findings_for(text, argv[0])
    if found:
        print(json.dumps({"tool": "ui-check-stub", "exit": 1, "total": len(found), "findings": found}))
        return 1
    print(json.dumps({"tool": "ui-check-stub", "exit": 0, "total": 0, "findings": []}))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))