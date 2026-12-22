#!/usr/bin/env python3
"""Runs the acid test in a real terminal on macOS and checks what it shows
assistive technology.

    python3 runner/run.py ghostty                 # every case, with the Rust program
    python3 runner/run.py kitty --case names -v   # one case, with every check
    python3 runner/run.py ghostty --with go --raw # the Go program, without its library
    python3 runner/run.py all --json out.json
    python3 runner/run.py ghostty --voiceover     # with VoiceOver, see README

Without --voiceover it reads the terminal's elements through the accessibility
API, opens the terminal behind other windows and doesn't take the focus.
Checks that need the focus are then skipped. The terminal that runs this needs
the Accessibility permission.
"""
import argparse
import json
import os
import pathlib
import shlex
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "cases")]
REPO = HERE.parent
ROOT = pathlib.Path(os.environ.get("OSC508_ROOT", "~/osc508")).expanduser()
GHOSTTY = ROOT / "ghostty-osc508/macos/build/Debug/Ghostty.app"
KITTY = ROOT / "kitty-osc508/kitty/launcher/kitty"
BOX = ROOT / "box-osc508/target/release/Box.app"
ZELLIJ = ROOT / "zellij-osc508/target/release/zellij"
FRONT = 'tell application "System Events" to bundle identifier of first process whose frontmost is true'
TERMINALS = ("ghostty", "kitty", "box", "zellij")
PROGRAMS = {"rust": [REPO / "rust/target/release/osc508-acid-test"], "go": [REPO / "go/acid-test"],
            "typescript": [shutil.which("node") or "node", REPO / "typescript/src/main.ts"]}


def client():
    """The accessibility client, compiled when it changes."""
    source = HERE / "axclient.swift"
    out = pathlib.Path(tempfile.gettempdir()) / f"osc508-axclient-{int(source.stat().st_mtime)}"
    if not out.exists():
        subprocess.run(["swiftc", "-O", str(source), "-o", str(out)], check=True)
    return subprocess.Popen([str(out)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)


class Runner:
    def __init__(self, terminal, front=False, program="rust", raw=False):
        self.terminal = terminal
        self.program = [*map(str, PROGRAMS[program]), *(["--raw"] if raw else [])]
        self.dir = pathlib.Path(tempfile.mkdtemp(prefix="acid-", dir="/tmp"))
        self.sock = self.dir / "control"
        self.server = socket.socket(socket.AF_UNIX)
        self.server.bind(str(self.sock))
        self.server.listen(1)
        self.server.settimeout(12)
        self.front = front
        self.procs = []
        self.held = {}
        self.voice = None
        self.show = False

    def print(self, step, dump):
        """The elements a step left, without the ones above the interface."""
        print(f"--- {step}: focused {dump['focused']}")
        root = next((i for i, e in enumerate(dump["elements"]) if "acid, " in str(e["attrs"].get("AXDescription") or e["attrs"].get("AXTitle"))), 0)
        depth = []
        for i, e in enumerate(dump["elements"]):
            depth.append(depth[e["parent"]] + 1 if e["parent"] >= 0 else 0)
            if i < root:
                continue
            a = {k: v for k, v in e["attrs"].items() if v not in ("", None, [], False) and k not in (
                "AXParent", "AXWindow", "AXTopLevelUIElement", "AXChildren", "AXVisibleChildren", "AXPosition", "AXSize", "AXRoleDescription",
                "AXChildrenInNavigationOrder", "AXEnabled", "AXActivationPoint")}
            print(f"{'  ' * depth[-1]}{i} {a} {[x.split(chr(10))[0] for x in e['actions']]} set={e['settable']}"[:900])

    def start(self):
        script = self.dir / "acid.sh"
        script.write_text(f"#!/bin/sh\nexec {shlex.join(self.program)} --control {self.sock} 2>{self.dir}/acid.log\n")
        script.chmod(0o755)
        self.before = before = set(self.pids())
        getattr(self, "start_" + self.terminal)(script)
        try:
            self.conn = self.server.accept()[0]
        except TimeoutError:
            log = self.dir / "acid.log"
            self.pid = ([p for p in self.pids() if p not in before] or [0])[-1]
            raise SystemExit(f"{self.terminal} didn't start the test: {log.read_text() if log.exists() else 'nothing ran'}") from None
        self.conn.settimeout(20)
        self.file = self.conn.makefile("r")
        hello = json.loads(self.file.readline())
        if not hello["supported"]:
            raise SystemExit(f"{self.terminal} says it doesn't support OSC 508")
        self.pid = self.procs[-1].pid if self.procs else [p for p in self.pids() if p not in before][-1]
        self.ax = client()
        self.ask_ax(cmd="attach", pid=self.pid)
        self.ask_ax(cmd="dump")  # the terminal learns that something is reading
        time.sleep(0.5)

    def app(self):
        return {"ghostty": GHOSTTY / "Contents/MacOS/ghostty", "zellij": GHOSTTY / "Contents/MacOS/ghostty",
                "kitty": KITTY, "box": BOX / "Contents/MacOS/box"}[self.terminal]

    def pids(self):
        path = str(self.app())
        if self.terminal == "kitty":
            path = str(KITTY.parent / "kitty.app/Contents/MacOS/kitty")
        if self.procs:
            return [p.pid for p in self.procs if p.poll() is None]
        out = subprocess.run(["ps", "-axo", "pid=,comm="], capture_output=True, text=True).stdout
        return sorted(int(line.split(None, 1)[0]) for line in out.splitlines() if line.split(None, 1)[1].strip().endswith(path.split("osc508/", 1)[-1]))

    def open(self, app, *args):
        subprocess.run(["open", "-n", *([] if self.front else ["-g"]), "-a", str(app), "--args", *map(str, args)], check=True)

    def start_ghostty(self, script):
        self.open(GHOSTTY, "--config-default-files=false", "--quit-after-last-window-closed=true", "--confirm-close-surface=false",
                  "--window-save-state=never", "--window-width=90", "--window-height=28", "--title=acid", f"--command={script}")
        if not self.front:
            self.window("New Window")  # it opens none until it comes to the front

    def window(self, item):
        """Opens a window from the app's menu, once the menu is there."""
        ax = client()
        end = time.time() + 8
        while time.time() < end:
            time.sleep(0.4)
            new = [p for p in self.pids() if p not in self.before]
            if not new:
                continue
            for q in ({"cmd": "attach", "pid": new[-1]}, {"cmd": "menu", "title": item}):
                ax.stdin.write(json.dumps(q) + "\n")
                ax.stdin.flush()
                a = json.loads(ax.stdout.readline())
            if a["result"] == 0:
                break
        ax.stdin.close()

    def start_kitty(self, script):
        args = ["--config", "NONE", "-o", "confirm_os_window_close=0", "-o", "remember_window_size=no", "-o", "initial_window_width=90c",
                "-o", "initial_window_height=28c", "-o", "macos_quit_when_last_window_closed=yes", "--title", "acid"]
        self.open(KITTY.parent / "kitty.app", *args, script)

    def zellij_env(self):
        home = self.dir / "home"
        (home / ".config/zellij").mkdir(parents=True)
        config = home / ".config/zellij/config.kdl"
        config.write_text('show_startup_tips false\nshow_release_notes false\nshow_setup_screen false\n')
        layout = home / "layout.kdl"
        return home, config, layout

    def start_zellij(self, script):
        """Ghostty with zellij in it, and the test in one of its panes."""
        home, config, layout = self.zellij_env()
        layout.write_text(f'layout {{\n  pane command="{script}" focus=true\n}}\n')
        wrap = self.dir / "zellij.sh"
        wrap.write_text(f"#!/bin/sh\nexport HOME={home} ZELLIJ_SOCKET_DIR={self.dir}/z\nmkdir -p $ZELLIJ_SOCKET_DIR\n"
                        f"exec {ZELLIJ} --config {config} -s acid -n {layout}\n")
        wrap.chmod(0o755)
        self.start_ghostty(wrap)

    def start_box(self, script):
        """Box shows the zellij sessions it finds. It gets a folder of its own
        with one session in it, so it never sees the user's."""
        front = subprocess.run(["osascript", "-e", FRONT], capture_output=True, text=True).stdout.strip()
        home, config, layout = self.zellij_env()
        layout.write_text(f'layout {{\n  pane command="{script}" focus=true\n}}\n')
        env = {"HOME": str(home), "ZELLIJ_SOCKET_DIR": str(self.dir / "z"), "BOX_ZELLIJ_PATH": str(ZELLIJ), "TERM": "xterm-256color"}
        (self.dir / "z").mkdir()
        subprocess.run([str(ZELLIJ), "--config", str(config), "attach", "acid", "--create-background", "options", "--default-layout", str(layout)],
                       env={**os.environ, **env}, check=True, capture_output=True, timeout=15)
        subprocess.run(["open", "-n", *([] if self.front else ["-g"]), *(x for k, v in env.items() for x in ("--env", f"{k}={v}")), "-a", str(BOX)], check=True)
        if not self.front:
            self.give_back(front)

    def give_back(self, app):
        """Box comes to the front when it starts. This puts back what was there."""
        end = time.time() + 6
        while time.time() < end and app:
            now = subprocess.run(["osascript", "-e", FRONT], capture_output=True, text=True).stdout.strip()
            if now != app:
                subprocess.run(["osascript", "-e", f'tell application id "{app}" to activate'], capture_output=True)
                return
            time.sleep(0.05)

    def ask(self, **q):
        self.conn.sendall(json.dumps(q).encode() + b"\n")
        a = json.loads(self.file.readline())
        if "error" in a:
            raise RuntimeError(a["error"])
        return a

    def ask_ax(self, **q):
        self.ax.stdin.write(json.dumps(q) + "\n")
        self.ax.stdin.flush()
        return json.loads(self.ax.stdout.readline())

    def find(self, dump, word):
        from view import TEXT
        for i, e in enumerate(dump["elements"]):
            if e["attrs"].get("AXRole") != "AXWindow" and any(word in str(e["attrs"].get(a, "")) for a in TEXT):
                return i, e
        return None, None

    def do(self, op, dump):
        """One of a step's `do` entries."""
        kind, *rest = op
        if kind in ("type", "key"):
            return self.voice.keys(kind, *rest) if self.voice else "skipped"
        i, e = self.find(dump, rest[0])
        if e is None:
            return "no element"
        if kind == "press":
            return self.ask_ax(cmd="perform", element=i, action="AXPress").get("result")
        if kind == "perform":
            return self.ask_ax(cmd="perform", element=i, action=rest[1]).get("result")
        if kind == "custom":
            name = next((a for a in e["actions"] if a.startswith(f"Name:{rest[1]}\n")), None)
            return self.ask_ax(cmd="perform", element=i, action=name).get("result") if name else "not offered"
        if kind == "set":
            return self.ask_ax(cmd="set", element=i, attr=rest[1], value=rest[2]).get("result")
        if kind == "select":
            return self.ask_ax(cmd="set", element=i, attr="AXSelectedTextRange", range=rest[1]).get("result")
        if kind == "hit":
            f = dump["elements"][i]["attrs"]
            x, y = f["AXPosition"][0] + f["AXSize"][0] / 2, f["AXPosition"][1] + f["AXSize"][1] / 2
            got = self.ask_ax(cmd="hit", x=x, y=y).get("element")
            return True if got == i else f"element {got} at {x:.0f},{y:.0f}"
        raise ValueError(op)

    def judge(self, step, dump, said, ops):
        from view import View
        return View(self.ask(cmd="state"), step, ax=dump, said=said, ops=ops).judge()

    def case(self, id):
        """[(step, verdicts)]"""
        from cases import CASES
        from record import record
        out = []
        self.ask_ax(cmd="dump")
        ops = []
        if self.voice:
            self.voice.take()
        for i, (s, _) in enumerate(record(CASES[id])):
            self.ask(**({"cmd": "next"} if i else {"cmd": "go", "case": id}))
            said = None
            if self.voice:
                said = self.voice.listen(max(s.wait, 2.5))
            else:
                time.sleep(s.wait)
            dump = self.ask_ax(cmd="dump")
            v = self.judge(s, dump, said, ops)
            notes = dump["notes"]
            for _ in range(0 if self.voice else 3):  # a slow terminal isn't a wrong one
                if all(x["ok"] is not False for x in v):
                    break
                time.sleep(0.4)
                dump = self.ask_ax(cmd="dump")
                notes = dump["notes"] = notes + dump["notes"]
                v = self.judge(s, dump, said, ops)
            out.append((s.name, v, said))
            if self.show:
                self.print(s.name, dump)
            ops = [self.do(op, dump) for op in s.do]
            if self.show and ops:
                print("did", list(zip(s.do, ops)))
            if ops:
                time.sleep(0.3)
        return out

    def stop(self):
        try:
            self.ask(cmd="quit")
        except Exception:
            pass
        time.sleep(0.5)
        if self.terminal in ("zellij", "box"):
            subprocess.run([str(ZELLIJ), "kill-session", "acid"], env={**os.environ, "HOME": str(self.dir / "home"), "ZELLIJ_SOCKET_DIR": str(self.dir / "z")},
                           capture_output=True)
        if getattr(self, "pid", 0):
            try:
                os.kill(self.pid, signal.SIGTERM)  # one this run started
            except ProcessLookupError:
                pass
        if hasattr(self, "ax"):
            self.ax.stdin.close()
        shutil.rmtree(self.dir, True)


def main():
    from cases import CASES
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("terminal", choices=[*TERMINALS, "all"])
    ap.add_argument("--case", action="append", choices=list(CASES), metavar="ID")
    ap.add_argument("--with", dest="program", choices=list(PROGRAMS), default="rust", help="which of the three programs to run")
    ap.add_argument("--raw", action="store_true", help="send every case without the program's library")
    ap.add_argument("--voiceover", action="store_true", help="listen to VoiceOver, which must be on. Takes the focus.")
    ap.add_argument("--json", help="save every verdict to this file")
    ap.add_argument("--dump", action="store_true", help="print the elements after every step")
    ap.add_argument("-v", action="store_true", help="show the checks that passed too")
    args = ap.parse_args()
    results = {}
    for name in TERMINALS if args.terminal == "all" else [args.terminal]:
        r = Runner(name, args.voiceover, args.program, args.raw)
        r.show = args.dump
        results[name] = {}
        print(f"== {name}")
        try:
            r.start()
            if args.voiceover:
                from voiceover import Voice
                r.voice = Voice(r.pid)
            for id in args.case or CASES:
                try:
                    steps = r.case(id)
                except Exception as e:
                    print(f"{id}: CRASHED {e}")
                    results[name][id] = {"error": str(e)}
                    if not r.pids():
                        raise SystemExit(f"{name} is gone") from e
                    continue
                results[name][id] = steps
                bad = [(s, v) for s, vs, _ in steps for v in vs if v["ok"] is False]
                skipped = sum(v["ok"] is None for _, vs, _ in steps for v in vs)
                print(f"{id:24} {'ok' if not bad else ''}{f'{len(bad)} failed' if bad else ''}{f', {skipped} skipped' if skipped else ''}")
                for s, vs, said in steps:
                    if args.v and said is not None:
                        print(f"    [{s}] heard {said}")
                    for v in vs:
                        if v["ok"] is False or args.v:
                            word = {True: "ok", None: "skip", False: v["level"]}[v["ok"]]
                            print(f"    {word:6} [{s}] {v['what']}{': ' + v['detail'][:300] if v['detail'] else ''}")
        finally:
            if r.voice:
                r.voice.stop()
            r.stop()
            if args.json:
                pathlib.Path(args.json).write_text(json.dumps(results, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
