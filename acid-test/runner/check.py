#!/usr/bin/env python3
"""Runs the programs in a fake terminal and checks that the tree that arrives
is the one the case says, in every step. No screen reader or real terminal is
involved, so this tests the programs and their libraries, on any Unix.

    python3 runner/check.py                     # all three
    python3 runner/check.py go --case filter    # one program, one case
    python3 runner/check.py --raw               # without the libraries

The fake terminal is osc508term.py from https://github.com/osc508/poc, which
has to be cloned next to this repository, or in the folder that OSC508_POC names.
"""
import argparse
import json
import os
import pathlib
import socket
import subprocess
import sys
import tempfile
import time

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent
POC = pathlib.Path(os.environ.get("OSC508_POC", REPO.parent.parent / "poc"))
sys.path[:0] = [str(HERE), str(REPO / "cases"), str(POC / "harness")]
from cases import CASES  # noqa: E402
from osc508term import Terminal  # noqa: E402
from record import record  # noqa: E402
from run import PROGRAMS  # noqa: E402

RELATIONS = ("children", "labelled_by", "described_by", "controls")
# Things a library may leave out or change on purpose.
FALSE = ("busy", "disabled", "required", "invalid", "protected", "multiline", "multiselectable", "readonly")
# What's wrong in a library's last release, so that it's shown without failing.
GO_COMBOBOX = "the Go library can't leave out a combobox's value, which makes one that opens a menu a text field (§7.10)"
KNOWN = {("go", "states"): GO_COMBOBOX, ("go", "combos"): GO_COMBOBOX}


def shape(nodes, root, focus):
    """A tree without its ids, which libraries choose themselves: each node by
    its place, and relations as places."""
    place, order, todo = {}, [], [root]
    while todo:
        i = todo.pop(0)
        if i in nodes and i not in place:
            place[i] = len(order)
            order.append(i)
            todo += nodes[i].get("children", [])
    out = []
    for i in order:
        n = {k: v for k, v in nodes[i].items() if k != "id" and v not in ([], None) and (v != "" or k == "value")}
        for r in RELATIONS:
            if r in n:
                n[r] = [place.get(x) for x in n[r]]
        if "active" in n:
            n["active"] = place.get(n["active"])
        for f in FALSE:
            if n.get(f) is False:
                del n[f]
        if n.get("value") == "" and n["role"] in ("textbox", "searchbox"):
            del n["value"]  # the same as none
        for f in ("num", "min", "max", "step"):
            if f in n:
                n[f] = float(n[f])
        if n.get("protected"):
            n.pop("value", None)
            n.pop("sel", None)
        elif "sel" in n:
            n["sel"] = {k: min(v, len(n.get("value", ""))) for k, v in n["sel"].items()}
        out.append(n)
    return {"focus": place.get(focus, 0), "nodes": out}


def differences(want, got):
    out = [f"focus: {got['focus']} instead of {want['focus']}"] if want["focus"] != got["focus"] else []
    if len(want["nodes"]) != len(got["nodes"]):
        return [*out, f"{len(got['nodes'])} nodes instead of {len(want['nodes'])}"]
    for a, b in zip(want["nodes"], got["nodes"]):
        for k in sorted({*a, *b}):
            if a.get(k) != b.get(k):
                out.append(f"{a['role']} {str(a.get('label'))[:20]}: {k} is {str(b.get(k))[:60]} instead of {str(a.get(k))[:60]}")
    return out


class Checker:
    def __init__(self, program, raw):
        self.dir = tempfile.mkdtemp(prefix="acid-", dir="/tmp")
        server = socket.socket(socket.AF_UNIX)
        server.bind(f"{self.dir}/control")
        server.listen(1)
        server.setblocking(False)
        self.t = Terminal([*map(str, PROGRAMS[program]), *(["--raw"] if raw else []), "--control", f"{self.dir}/control"])
        self.conn, self.buf = None, b""
        end = time.time() + 8
        while not self.conn:
            self.t.pump(0.02)
            try:
                self.conn = server.accept()[0]
            except BlockingIOError:
                if time.time() > end:
                    raise SystemExit(f"{program} didn't start: {self.t.screen_text()}") from None
        self.conn.setblocking(False)
        assert self.read()["supported"]

    def read(self, timeout=20):
        end = time.time() + timeout
        while b"\n" not in self.buf:
            self.t.pump(0.005)
            try:
                data = self.conn.recv(1 << 20)
                if not data:
                    raise SystemExit(f"the program has gone: {self.t.screen_text()}")
                self.buf += data
            except BlockingIOError:
                if time.time() > end:
                    raise SystemExit("the program doesn't answer") from None
        line, self.buf = self.buf.split(b"\n", 1)
        reply = json.loads(line)
        if "error" in reply:
            raise RuntimeError(reply["error"])
        return reply

    def ask(self, **q):
        self.conn.sendall(json.dumps(q).encode() + b"\n")
        return self.read()

    def case(self, id):
        out = []
        for i, (step, _) in enumerate(record(CASES[id])):
            self.ask(**({"cmd": "next"} if i else {"cmd": "go", "case": id}))
            self.t.settle(quiet=0.05, timeout=3)
            state = self.ask(cmd="state")
            if step.exact and state["enabled"] and state["nodes"]:
                want = shape({n["id"]: n for n in state["nodes"]}, 1, state["focus"])
                got = shape(self.t.nodes, self.t.root, self.t.focus)
                # The fake terminal keeps a tree that these cases break on purpose.
                if id != "nonsense":
                    out += [f"[{step.name}] {d}" for d in differences(want, got)]
        return out

    def stop(self):
        self.ask(cmd="quit")
        self.t.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("program", nargs="*", help="rust, go, typescript")
    ap.add_argument("--case", action="append", choices=list(CASES), metavar="ID")
    ap.add_argument("--raw", action="store_true")
    args = ap.parse_args()
    programs = args.program or list(PROGRAMS)
    if len(programs) > 1:  # side by side, since most of the time goes on waiting
        rest = [x for id in args.case or () for x in ("--case", id)] + ["--raw"] * args.raw
        runs = [subprocess.Popen([sys.executable, __file__, p, *rest]) for p in programs]
        sys.exit(max([r.wait() for r in runs]))
    failed = 0
    for program in programs:
        c = Checker(program, args.raw)
        for id in args.case or CASES:
            errors = dict(c.t.errors)
            bad = c.case(id)
            if not (args.raw or CASES[id].raw):  # those break it on purpose
                bad += [f"broke the spec: {e}" for e in c.t.errors if c.t.errors[e] != errors.get(e, 0)]
            known = None if args.raw else KNOWN.get((program, id))
            if known:
                rest = [b for b in bad if "combobox" not in b or "value is" not in b]
                if len(rest) < len(bad):
                    print(f"{program}: {id}: known, {known}")
                bad = rest
            failed += len(bad)
            for b in bad[:12]:
                print(f"{program}: {id}: {b}")
            if len(bad) > 12:
                print(f"{program}: {id}: and {len(bad) - 12} more")
        c.stop()
        print(f"{program}: done")
    sys.exit(failed > 0)


if __name__ == "__main__":
    main()
