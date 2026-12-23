#!/usr/bin/env python3
"""Runs the acid test in Windows Terminal and checks what NVDA says, from NVDA's log.

    python windows.py WindowsTerminal.exe acid.exe nvda.log out.json [case ...]
"""
import ctypes, json, pathlib, re, socket, subprocess, sys, time
from ctypes import wintypes
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "cases"))
from cases import CASES
from record import record
u = ctypes.windll.user32
exe, acid, log, out, *ids = sys.argv[1:]
ids = ids[0].split(",") if ids else []
log = pathlib.Path(log)
VK = {"up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27, "delete": 8, "return": 13, "tab": 9}


def press(vk):
    ext = 1 if 0x21 <= vk <= 0x28 else 0
    u.keybd_event(vk, 0, ext, 0); u.keybd_event(vk, 0, ext | 2, 0)


def windows():
    found = []
    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(h, _):
        o, n = wintypes.DWORD(), ctypes.create_unicode_buffer(256)
        u.GetWindowThreadProcessId(h, ctypes.byref(o)); u.GetClassNameW(h, n, 256)
        if n.value == "CASCADIA_HOSTING_WINDOW_CLASS" and u.IsWindowVisible(h):
            found.append(h)
        return True
    u.EnumWindows(each, 0)
    return set(found)


def spoken(text):
    lines = []
    for m in re.finditer(r"^IO - speech\.speech\.speak \(([\d:.]+)\).*\r?\nSpeaking \[(.*)\]\r?$", text, re.M):
        words = re.sub(r"\w+Command ?\([^()]*\)", "", m[2])
        said = [a or b for a, b in re.findall(r"'((?:[^'\\]|\\.)*)'|\"((?:[^\"\\]|\\.)*)\"", words)]
        lines.append((m[1], "  ".join(said)))
    return lines


class Log:
    def __init__(self): self.at = log.stat().st_size
    def take(self):
        with open(log, "rb") as f:
            f.seek(self.at); data = f.read()
        return data
    def next(self, wait):
        start = last = time.monotonic(); n = 0
        while time.monotonic() < start + 8:
            d = self.take()
            if len(d) != n: n, last = len(d), time.monotonic()
            if time.monotonic() - start >= max(wait, 0.9) and time.monotonic() - last >= 0.6: break
            time.sleep(0.05)
        self.at += len(d)
        return d.decode("utf-8", "replace")


def judge(s, said, raw):
    text = "\n".join(x for _, x in said); bad = []; at = 0
    for w in s.hear or []:
        i = text.find(w, at)
        if i < 0: bad.append(f"didn't hear {w!r}" + (" in order" if w in text else ""))
        else: at = i + len(w)
    for w in s.once or []:
        n = sum(w in x for _, x in said)
        if n != 1: bad.append(f"{w!r} heard {n} times")
    for w in s.hush or []:
        if w in text: bad.append(f"{w!r} shouldn't be said")
    if re.search(r"^(ERROR|CRITICAL)", raw, re.M): bad.append("NVDA logged an error")
    return bad


srv = socket.create_server(("127.0.0.1", 0)); srv.settimeout(15)
before = windows()  # one process may own them all
app = subprocess.Popen([exe, acid, "--control", f"tcp:127.0.0.1:{srv.getsockname()[1]}"])
res = {}
try:
    conn = srv.accept()[0]; conn.settimeout(20); f = conn.makefile("r", encoding="utf-8")
    print(f.readline().strip())
    def ask(**q):
        conn.sendall(json.dumps(q).encode() + b"\n"); return json.loads(f.readline())
    end = time.monotonic() + 20
    while not (new := windows() - before) and time.monotonic() < end: time.sleep(0.2)
    h = new.pop()
    press(0xFF); u.SetForegroundWindow(h); time.sleep(3)
    front = lambda: u.GetForegroundWindow() == h
    L = Log()
    for id in ids or CASES:
        res[id] = []
        for i, (s, _) in enumerate(record(CASES[id])):
            if not front(): raise SystemExit("the terminal isn't in front")
            ask(**({"cmd": "next"} if i else {"cmd": "go", "case": id}))
            raw = L.next(s.wait or 0); said = spoken(raw); bad = judge(s, said, raw)
            st = ask(cmd="state")
            res[id].append({"step": s.name, "said": said, "bad": bad, "actions": st["actions"], "demands": st["demands"], "typed": st["typed"]})
            print(f"{'BAD' if bad else 'ok '} {id} [{s.name}] {[x for _, x in said]} {bad or ''}", flush=True)
            for op in s.do or []:
                if op[0] == "key": press(VK[op[1]]); time.sleep(0.3)
                elif op[0] == "type":
                    for c in op[1]: press(ord(c.upper())); time.sleep(0.3)
finally:
    pathlib.Path(out).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    try: ask(cmd="quit")
    except Exception as e: print('quit', e)
    if app.poll() is None: time.sleep(1); app.kill()
