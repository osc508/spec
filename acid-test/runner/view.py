"""What a terminal made of a step: the platform's tree, the notifications it
posted and what a screen reader said, with the checks that apply to them."""
import re

LEAK = "wallpaper"  # in every line that's drawn, and in no node
TEXT = ("AXTitle", "AXDescription", "AXValue", "AXHelp", "AXPlaceholderValue", "AXValueDescription", "AXCustomContent")
PRESS = {"click": "AXPress", "increment": "AXIncrement", "decrement": "AXDecrement",
         "show_context_menu": "AXShowMenu", "dismiss": "AXCancel"}


class El:
    """One element. `el["AXRole"]` is an attribute, None if it has none."""

    def __init__(self, view, i, raw):
        self.view, self.i, self.raw = view, i, raw
        self.attrs, self.actions, self.settable = raw["attrs"], raw["actions"], raw["settable"]

    def __getitem__(self, name):
        return self.attrs.get(name)

    @property
    def parent(self):
        return self.view.els[self.raw["parent"]] if self.raw["parent"] >= 0 else None

    @property
    def kids(self):
        return [e for e in self.view.els if e.raw["parent"] == self.i]

    @property
    def text(self):
        return " | ".join(str(self[a]) for a in TEXT if isinstance(self[a], str) and self[a])

    @property
    def name(self):
        """What a screen reader takes the element's name from."""
        if self["AXTitle"] or self["AXDescription"]:
            return self["AXTitle"] or self["AXDescription"]
        ui = self["AXTitleUIElement"]
        if isinstance(ui, dict) and ui["ref"] >= 0:
            return self.view.els[ui["ref"]].text
        return self["AXValue"] if self["AXRole"] == "AXStaticText" else None

    @property
    def role(self):
        return "/".join(filter(None, (self["AXRole"], self["AXSubrole"])))

    @property
    def custom(self):
        return [a.split("\n")[0][5:] for a in self.actions if a.startswith("Name:")]

    @property
    def frame(self):
        p, s = self["AXPosition"], self["AXSize"]
        return (*p, *s) if p and s else None

    def up(self):
        e = self.parent
        while e:
            yield e
            e = e.parent


class Sent:
    """What the program says it has sent and been sent."""

    def __init__(self, state, labels=None):
        self.nodes = {n["id"]: n for n in state["nodes"]}
        for id, label in (labels or {}).items():
            self.nodes[id] = {**self.nodes[id], "label": label}
        self.focus, self.top, self.enabled = state["focus"], state["top"], state["enabled"]
        self.typed, self.actions, self.demands = state["typed"], state["actions"], state["demands"]


class View:
    """`view.el("amber")` is the element that has that word in its text, and
    `view.t` is what the program has sent and been sent."""

    def __init__(self, state, step, **q):
        self.t, self.step = Sent(state, step.labels), step
        ax = q.get("ax") or {}
        self.raw = ax
        self.els = [El(self, i, r) for i, r in enumerate(ax.get("elements", []))]
        self.front = ax.get("front", False)
        self.notes = ax.get("notes", [])
        self.said = q.get("said")
        self.ops = q.get("ops", [])
        f = ax.get("focused")
        if isinstance(f, int) and f == 0:
            f = None  # only the window
        self.focused = self.els[f["ref"]] if isinstance(f, dict) and f["ref"] >= 0 else (self.els[f] if isinstance(f, int) and f >= 0 else None)

    # For cases

    def el(self, word, role=None):
        found = [e for e in self.els if e.parent and word in e.text and (not role or e.role.startswith(role))]
        # Some containers repeat the text of what's in them.
        inner = [e for e in found if not any(e in o.up() for o in found)] if len(found) > 1 else found
        named = [e for e in found if e.name == word]
        return (named or inner or [None])[0]

    def named(self, label):
        """The element with exactly this name, or one that has it in its text."""
        return next((e for e in self.els if e.parent and e.name == label), None) or self.el(label)

    def has(self, word):
        return self.el(word) is not None

    def count(self, word):
        return sum(word in e.text for e in self.els if e.parent)

    def attr(self, word, name):
        e = self.el(word)
        return e[name] if e else None

    def is_at(self, word):
        """Whether the focus is on this. None if the terminal reports none,
        which some only do in front."""
        if not self.front and not self.focused:
            return None
        return bool(self.focused and word in self.focused.text)

    def announced(self, word):
        if not self.front:
            return None
        return any(word in str(n.get("announcement", "")) for n in self.notes)

    def did(self, what, id=None):
        return [a for a in self.t.actions if a["do"] == what and (id is None or a["node"] == id)]

    def differs(self, a, b, ignore=()):
        """The attributes in which two elements differ, apart from their place
        and their names."""
        a, b = self.el(a), self.el(b)
        if not a or not b:
            return None
        skip = {"AXPosition", "AXSize", "AXFrame", "AXActivationPoint", "AXIndex", "AXTitle", "AXDescription", "AXParent", "AXIdentifier",
                "AXFocused", "AXRowIndexRange", "AXSharedCharacterRange", "AXNextContents", "AXPreviousContents",
                "AXChildren", "AXVisibleChildren", "AXChildrenInNavigationOrder", "AXContents", "AXVisibleText", *ignore}
        d = {k for k in {*a.attrs, *b.attrs} - skip if a[k] != b[k]}
        if set(x.split("\n")[0] for x in a.actions) != set(x.split("\n")[0] for x in b.actions):
            d.add("actions")
        if a.settable != b.settable:
            d.add("settable")
        return d

    # The checks

    def judge(self):
        out = []

        def add(what, ok, level="bug", detail=""):
            out.append({"what": what, "ok": ok, "level": level, "detail": detail})

        if "elements" in self.raw:
            add("the terminal has a window", bool(self.els))
            for what, ok, level, detail in self.everywhere():
                add(what, ok, level, detail)
            for c in self.step.checks:
                what, test, level = (*c, "bug")[:3]
                try:
                    got = test(self)
                except Exception as e:  # a check that finds nothing to look at has failed
                    got = (False, f"{type(e).__name__}: {e}")
                ok, detail = got if isinstance(got, tuple) else (got, "")
                add(what, None if ok is None else bool(ok), level, str(detail))
            if self.step.focused:
                add(f"focus is on {self.step.focused}", self.is_at(self.step.focused), "bug", self.focused.text if self.focused else "nothing")
        if self.said is not None:
            heard = " ¦ ".join(self.said)
            at = 0
            for w in self.step.hear:  # in order, but a phrase can have its words in any
                found = next((i for i, x in enumerate(self.said) if i >= at and w.lower() in x.lower()), None)
                add(f"says {w}", found is not None, "speech", heard)
                at = at if found is None else found
            for w in self.step.once:
                add(f"says {w} once", len(re.findall(re.escape(w), heard, re.I)) == 1, "speech", heard)
            for w in self.step.hush:
                add(f"doesn't say {w}", w.lower() not in heard.lower(), "speech", heard)
            if self.step.exact and self.replaces():
                add(f"doesn't read the screen", LEAK not in heard, "speech", heard)
        return out

    def replaces(self):
        t = self.t
        return bool(t.enabled and t.nodes and t.top.get("presentation") != "supplement"
                    and not any(n.get("role") == "terminal" for n in t.nodes.values()))

    def everywhere(self):
        """What holds in every step whose tree the terminal should have."""
        t = self.t
        if not self.step.exact or not t.enabled or not t.nodes:
            return
        if self.replaces():
            leaks = [e.role for e in self.els if LEAK in e.text and e.parent]
            yield "the screen's text is hidden", not leaks, "bug", ", ".join(leaks)
        shown, lost, extra, unnamed = set(), [], [], []
        todo = [1]
        while todo:
            n = t.nodes.get(todo.pop())
            if n and not n.get("hidden") and n["id"] not in shown:
                shown.add(n["id"])
                todo += n.get("children", [])
        names = {i for n in t.nodes.values() for i in n.get("labelled_by", ())}
        for i, n in t.nodes.items():
            label = n.get("label")
            if not isinstance(label, str) or not label.strip():
                continue
            e = self.el(label)
            if i in shown and not e:
                (lost if n["role"] != "generic" else unnamed).append(f"{n['role']} {label[:40]!r}")
            if i not in shown and e and i not in names:
                extra.append(f"{n['role']} {label[:40]!r}")
        yield "every label reaches the platform", not lost, "bug", ", ".join(lost[:8])
        yield "a generic node's label does too", not unnamed, "gap", ", ".join(unnamed)
        yield "hidden nodes don't", not extra, "bug", ", ".join(extra[:8])
        wrong = []
        for i in shown:
            n = t.nodes[i]
            e = self.named(n["label"]) if isinstance(n.get("label"), str) and n["label"].strip() else None
            if not e or sum(m.get("label") == n["label"] for m in t.nodes.values()) > 1:
                continue
            listed = set(n.get("actions", ())) if self.step.offered and not n.get("disabled") else set()
            for a, ax in PRESS.items():
                if (ax in e.actions) != (a in listed):
                    wrong.append(f"{n['role']} {n['label'][:30]}: {'no ' if a in listed else 'unlisted '}{a}")
        yield "actions offered are the ones listed", not wrong, "gap", ", ".join(wrong[:8])
        yield "no element is in the tree twice", not self.raw.get("repeated"), "bug", str(self.raw.get("repeated"))
