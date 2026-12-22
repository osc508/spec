#!/usr/bin/env python3
"""Writes cases.json from cases.py, for the three programs. With --check, fails
if the files aren't up to date. Either way, every case has to name sections
that the spec has."""
import json
import pathlib
import re
import sys

from cases import CASES
from record import record

HERE = pathlib.Path(__file__).resolve().parent
# Go can only embed files from its own folder.
OUT = [HERE / "cases.json", HERE.parent / "go/cases.json"]


def main():
    spec = set(re.findall(r"^#+ (\d+(?:\.\d+)?)\.? ", (HERE.parents[1] / "osc508.md").read_text(encoding="utf-8"), re.M))
    for id, c in CASES.items():
        for section in c.section.split(", "):
            if section not in spec:
                sys.exit(f"{id} is about §{section}, which isn't in the spec")
    cases = [{"id": id, "title": c.title, "section": c.section, "why": c.why, "raw": c.raw, "quiet": c.quiet,
              "steps": [{"name": s.name, "summary": s.summary(), "draw": s.draw, "ops": ops} for s, ops in record(c)]}
             for id, c in CASES.items()]
    # A case to a line keeps changes readable.
    text = "[\n" + ",\n".join(json.dumps(c, ensure_ascii=False, separators=(",", ":")) for c in cases) + "\n]\n"
    if "--check" in sys.argv:
        old = [p.name for p in OUT if not p.exists() or p.read_text(encoding="utf-8") != text]
        if old:
            sys.exit("cases.json is out of date: run python3 cases/build.py")
        return
    for p in OUT:
        p.write_text(text, encoding="utf-8")
    print(f"{len(cases)} cases, {sum(len(c['steps']) for c in cases)} steps, {len(text) // 1024} KB")


if __name__ == "__main__":
    main()
