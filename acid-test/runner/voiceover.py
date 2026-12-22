"""Listens to VoiceOver and presses keys, for run.py --voiceover.

VoiceOver has to be on, with "Allow VoiceOver to be controlled with
AppleScript" turned on in VoiceOver Utility. This changes neither setting.
"""
import queue
import subprocess
import threading
import time

# Prints each new phrase. AppleScript can only give the last one, so one that's
# replaced within a few hundredths of a second is missed.
LISTEN = '''
set oldPhrase to ""
repeat
    try
        tell application "VoiceOver" to set newPhrase to content of last phrase
        if newPhrase is not oldPhrase then
            set oldPhrase to newPhrase
            log newPhrase
        end if
    end try
    delay 0.02
end repeat
'''
KEYS = {"up": 126, "down": 125, "left": 123, "right": 124, "delete": 51, "return": 36, "tab": 48}


def script(source):
    r = subprocess.run(["osascript", "-e", source], capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(r.stderr.strip())
    return r.stdout.strip()


class Voice:
    def __init__(self, pid):
        self.pid = pid
        script('tell application "VoiceOver" to get content of last phrase')  # fails now rather than in every case
        self.heard = queue.Queue()
        self.proc = subprocess.Popen(["osascript", "-e", LISTEN], stderr=subprocess.PIPE, text=True)
        threading.Thread(target=lambda: [self.heard.put(line.rstrip("\n")) for line in self.proc.stderr], daemon=True).start()
        self.take()

    def take(self):
        out = []
        while not self.heard.empty():
            out.append(self.heard.get())
        return out

    def listen(self, seconds, quiet=1.2):
        """What's said from now, until it has been quiet for a while."""
        out, start, last = [], time.time(), time.time()
        while time.time() < start + 8:
            new = self.take()
            if new:
                out += new
                last = time.time()
            # VoiceOver's hint comes when it has nothing else to say.
            hinted = any("You are currently" in x for x in out)
            if time.time() - start >= seconds and (hinted or time.time() - last >= quiet):
                break
            time.sleep(0.05)
        return out

    def in_front(self):
        return script('tell application "System Events" to unix id of first process whose frontmost is true') == str(self.pid)

    def keys(self, kind, what):
        """Presses keys, only while the terminal under test is in front, so
        they never end up in another app."""
        for k in [what] if kind == "key" else what:
            if not self.in_front():
                raise RuntimeError("the terminal isn't in front, so no key was pressed")
            script(f'tell application "System Events" to {f"key code {KEYS[k]}" if kind == "key" else f"keystroke {chr(34)}{k}{chr(34)}"}')
            time.sleep(0.35)
        return "pressed"

    def stop(self):
        self.proc.terminate()
