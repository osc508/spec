"""Turns the cases in cases.py into the list of operations that every program
performs. Nothing here talks to a terminal.

An operation is an object with an `op`:

    show       a whole new tree: nodes, focus, top (presentation and region)
    patch      some nodes changed: nodes, removed, focus, top
    hold       the same as show, but only remembered, not sent
    full       send the whole tree again
    announce   text, priority
    write      data, straight to the terminal, with the session's key in place
               of `:k=KEY`, or nothing if there is none
    sleep      ms
    disable, enable    end the session and start one: actions, text say
                       whether modes 2509 and 2510 are turned on
    inline     draw nothing from now on, the case does it
    behave     what keys and actions do from now on, see the programs
    keys       give the behaviour these keys, unless real ones have come
    forget     drop the actions and demands that have been noted

These are for raw cases only, which break rules that the libraries keep:

    want       turn mode 2509 on without starting again
    pretend    act as if there's a session: on
    skip       leave out this many sequence numbers: n
    ignore     don't answer demands: on
    message    one update as given: nodes, focus, room (base64 bytes in each
               sequence), between (written after each), drop (sequences left
               off the end), same_seq (the number isn't used up)
"""
import copy

KINDS = {"list", "text", "slider", "toggle", "filter"}
RAW = {"want", "pretend", "skip", "ignore", "message"}


class Step:
    """What a case expects once it has sent something.

    hear     words a screen reader should say, in this order
    once     words it should say exactly once
    hush     words it shouldn't say
    checks   (what, test) or (what, test, level) on the platform's tree. The
             test gets a View. Level "bug" means the spec is broken, and "gap"
             that something the program said gets lost, without a clear rule
             against it.
    do       what the runner does next, before it asks for the next step
    draw     False if the case has drawn the screen itself
    exact    False if the terminal shouldn't have this step's tree
    labels   {id: label} where the terminal should change what was sent
    offered  False if the program takes no actions
    wait     seconds to wait before looking
    """

    def __init__(self, name, hear=(), once=(), hush=(), checks=(), do=(), wait=0.4, focused=None, exact=True, draw=True, labels=None, offered=True):
        self.name, self.hear, self.once, self.hush = name, list(hear), list(once), list(hush)
        self.checks, self.do, self.wait, self.focused, self.exact, self.draw = list(checks), list(do), wait, focused, exact, draw
        self.labels, self.offered = labels or {}, offered

    def summary(self):
        out = []
        if self.hear:
            out.append("Hear: " + ", then ".join(self.hear))
        if self.once:
            out.append("Hear once: " + ", ".join(self.once))
        if self.hush:
            out.append("Don't hear: " + ", ".join(self.hush))
        if self.do:
            out.append("Then: " + ", ".join(" ".join(map(str, d)) for d in self.do))
        return ". ".join(out) or "Look around: everything in the tree should be there"


def node(id, role, label=None, kids=(), **fields):
    n = {"id": id, "role": role}
    if label is not None:
        n["label"] = label
    if kids:
        n["children"] = [k if isinstance(k, int) else k["id"] for k in kids]
    n.update({k: v for k, v in fields.items() if v is not None})
    return n


class Recorder:
    """What a case calls `t`."""

    def __init__(self):
        self.ops, self.nodes, self.focus = [], {}, 1

    def op(self, name, **fields):
        self.ops.append(copy.deepcopy({"op": name, **{k: v for k, v in fields.items() if v is not None}}))

    def lay_out(self, nodes):
        """Gives nodes without bounds a row each, below the title. A case
        passes "none" for a node that shouldn't have any."""
        for i, n in enumerate(nodes):
            if n.get("bounds") == "none":
                del n["bounds"]
            elif "bounds" not in n and not n.get("children"):
                n["bounds"] = [0, 3 + i % 18, 60, 1]
        return nodes

    def show(self, nodes, focus=None, op="show", **top):
        nodes = self.lay_out(nodes)
        self.nodes, self.focus = {n["id"]: n for n in nodes}, focus or 1
        self.op(op, nodes=nodes, focus=self.focus, top=top)

    def hold(self, nodes, focus=None, **top):
        self.show(nodes, focus, "hold", **top)

    def patch(self, *nodes, removed=(), focus=None, draw=None, **top):
        nodes = self.lay_out(list(nodes))
        self.nodes.update({n["id"]: n for n in nodes})
        for r in removed:
            self.nodes.pop(r, None)
        self.focus = focus or self.focus
        self.op("patch", nodes=nodes, removed=list(removed) or None, focus=focus, top=top or None, draw=draw)

    def change(self, id, **fields):
        """The node as it is, with some fields changed. None removes one."""
        n = {**self.nodes[id], **fields}
        return {k: v for k, v in n.items() if v is not None}

    def message(self, nodes, **fields):
        self.op("message", nodes=self.lay_out(nodes), focus=self.focus, **fields)

    def announce(self, text, priority="polite"):
        self.op("announce", text=text, priority=priority)

    def write(self, *parts):
        self.op("write", data="".join(parts))

    def enable(self, actions=True, text=True):
        self.op("enable", actions=actions, text=text)

    def behave(self, kind, **fields):
        assert kind in KINDS
        self.op("behave", kind=kind, **fields)

    def keys(self, *keys):
        self.op("keys", keys=list(keys))

    def __getattr__(self, name):
        if name in {"disable", "full", "forget", "inline", "sleep", *RAW}:
            return lambda **fields: self.op(name, **fields)
        raise AttributeError(name)


def record(case):
    """[(step, its operations)], after checking that only raw cases do what a
    library won't."""
    t, out = Recorder(), []
    for step in case.run(t):
        out.append((step, t.ops))
        t.ops = []
    assert not t.ops, "operations after the last step"
    if not case.raw:
        for _, ops in out:
            for op in ops:
                assert op["op"] not in RAW, op["op"]
                assert not any("hidden" in n for n in op.get("nodes", ())), "the libraries have no hidden"
    return out
