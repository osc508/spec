"""The cases. Each is a generator that sends something and yields a Step
saying what should come of it. Labels are words that appear nowhere else in
the case, so whatever is heard or found can be traced to the field it's from.
"""
from collections import namedtuple

from record import Step, node

Case = namedtuple("Case", "title section why run raw quiet")
CASES = {}
CLEAR = "\x1b]508;t=clear:k=KEY\x1b\\"

ROLES = """generic group region heading paragraph text separator toolbar document log status alert timer figure image note code
button link checkbox radio radiogroup switch textbox searchbox combobox slider spinbutton progressbar meter scrollbar
list listitem listbox option menu menubar menuitem menuitemcheckbox menuitemradio tablist tab tabpanel tree treeitem
table grid row rowgroup cell gridcell columnheader rowheader dialog alertdialog tooltip""".split()


def case(id, section, title, raw=False, quiet=False):
    """raw is for cases that send what the libraries refuse to, and quiet for one
    that never starts a session."""
    def add(f):
        CASES[id] = Case(title, section, " ".join((f.__doc__ or "").split()), f, raw, quiet)
        return f
    return add


def group(label, kids, id=1, **f):
    return node(id, "group", label, kids, **f)


def options(names, first=10, current=0, **f):
    return [node(first + i, "option", x, pos=i + 1, size=len(names), selected=i == current, actions=["click"], **f) for i, x in enumerate(names)]


def field(id, role, label, value="", caret=None, **f):
    caret = len(value) if caret is None else caret
    sel = caret if isinstance(caret, dict) else {"anchor": caret, "focus": caret}
    return node(id, role, label, value=value, sel=sel, **f)


# Names and other text


@case("roles", "7.6", "Every role, with every kind of text")
def _(t):
    """A label, value, description or placeholder that a role has no place for gets lost without anyone noticing."""
    for part in (ROLES[:19], ROLES[19:38], ROLES[38:]):
        items = [node(10 + i, r, f"{r}amber", value=f"{r}dune", description=f"{r}birch", placeholder=f"{r}cedar") for i, r in enumerate(part)]
        lost = {}
        for word, name in (("dune", "value"), ("birch", "description"), ("cedar", "placeholder")):
            lost[name] = lambda v, w=word, part=part: (lambda gone: (not gone, ", ".join(gone)))(
                [r for r in part if not v.has(r + w) and (w != "cedar" or r in ("textbox", "searchbox", "combobox"))])
        t.show([group("Everything", items), *items])
        yield Step(f"{part[0]} to {part[-1]}", checks=[(f"every {n} reaches the platform", f, "gap") for n, f in lost.items()])


@case("states", "7.3", "Every state, one at a time")
def _(t):
    """Pairs of controls that are the same but for one field. If the platform's two elements are the same too, that field never reaches anyone."""
    pairs = [("option", "selected", True), ("checkbox", "checked", True), ("checkbox", "checked", "mixed"), ("treeitem", "expanded", True),
             ("button", "expanded", False), ("combobox", "expanded", True), ("button", "pressed", False), ("list", "busy", True), ("button", "disabled", True), ("textbox", "required", True),
             ("textbox", "invalid", True), ("textbox", "protected", True), ("textbox", "multiline", True), ("listbox", "multiselectable", True),
             ("textbox", "readonly", True), ("slider", "num", 5), ("slider", "min", -3), ("slider", "max", 70), ("slider", "step", 5),
             ("heading", "level", 3), ("treeitem", "level", 3), ("text", "lang", "fr"), ("listitem", "pos", 2), ("table", "rows", 900), ("table", "cols", 7)]
    for part in range(0, len(pairs), 9):
        some = pairs[part:part + 9]
        items = []
        for i, (role, f, v) in enumerate(some):
            base = {"checked": False} if f == "checked" else {"size": 9} if f == "pos" else {}
            items += [node(10 + 2 * i, role, f"plain{i}x", **base), node(11 + 2 * i, role, f"special{i}x", **{**base, f: v})]
        t.show([group("Pairs", items), *items])
        yield Step(f"states {part + 1} to {part + len(some)}", checks=[
            (f"{f}={v} on a {role} shows", lambda view, i=i: (lambda d: (bool(d), ", ".join(sorted(d or []))))(view.differs(f"plain{i}x", f"special{i}x")), "gap")
            for i, (role, f, v) in enumerate(some)])


@case("labelled-by", "7.3, 7.7", "Names and descriptions that come from other nodes")
def _(t):
    """§7.7 says a control may get its name through labelled_by alone. A terminal that ignores it leaves the control with no name."""
    items = [node(2, "text", "Amber"), node(3, "textbox", value="dune", labelled_by=[2], sel={"anchor": 0, "focus": 0}),
             node(4, "text", "Birch"), node(5, "button", labelled_by=[2, 4], actions=["click"], description="twonames"),
             node(6, "text", "Cedar hint"), node(7, "button", "Fig", described_by=[6], actions=["click"])]
    t.show([group("Relations", items), *items], focus=3)
    yield Step("labelled by another node", hear=["Amber", "dune"], checks=[
        ("a field named by labelled_by has a name", lambda v: "Amber" in str(v.el("dune").name)),
        ("two labels are both in the name", lambda v: all(w in str(v.el("twonames").name) for w in ("Amber", "Birch"))),
        ("described_by gives a description", lambda v: "Cedar" in str(v.el("Fig")["AXHelp"]) or v.el("Fig")["AXCustomContent"] is not None, "gap")])
    items = [node(2, "button", "Amber", labelled_by=[3], actions=["click"]), node(3, "button", "Birch", labelled_by=[2], actions=["click"]),
             node(4, "button", "Cedar", labelled_by=[4], actions=["click"])]
    t.show([group("Loops", items), *items], focus=2)
    yield Step("nodes that name each other", checks=[("still there", lambda v: v.has("Cedar"))])


@case("odd-text", "7.3, 12.1", "Text that's hard to say")
def _(t):
    """Empty names, only spaces, markup, right-to-left text, bidi controls, emoji made of several characters, and 1,024 bytes of it."""
    texts = {2: "", 3: "   ", 4: "<b>Bold</b> &amp; %s %@ \\n", 5: "שלום עולם", 6: "abc\u202edef", 7: "👩‍👩‍👧‍👦 family", 8: "e\u0301te\u0301", 9: "语" * 341,
             10: "zero\u200bwidth", 11: "Ghostty window, close button"}
    items = [node(i, "button", s, actions=["click"], description=f"text{i}") for i, s in texts.items()]
    t.show([group("Odd text", items), *items])
    yield Step("odd names", labels={6: "abc\u200bdef"}, checks=[
        ("a bidi override is replaced", lambda v: "\u202e" not in v.el("text6").text),
        ("markup is only text", lambda v: "<b>Bold</b> &amp; %s %@" in v.el("text4").text),
        ("the program's name comes with its controls", lambda v: any("acid" in e.text for e in v.el("close button").up()))])


@case("numbers", "7.3", "Numbers at the edges")
def _(t):
    """min equal to max divides by zero when a terminal works out a percentage. Values may also be out of range, enormous or not whole."""
    rows = {"level": (0, 0, 0), "beyond": (15, 0, 10), "below": (-5, 0, 10), "backwards": (5, 10, 0), "vast": (1e308, -1e308, 1e308), "tiny": (0.1, 0, 0.3)}
    items = [node(10 + i, "progressbar", k, num=n, min=a, max=b) for i, (k, (n, a, b)) in enumerate(rows.items())]
    items += [node(20, "progressbar", "unknown"), node(21, "slider", "volume", num=3, min=0, max=11, value="three of eleven", actions=["increment", "decrement"]),
              node(22, "option", "zeroth", pos=5, size=2), node(23, "option", "many", pos=1, size=4294967295)]
    t.show([group("Numbers", items), *items], focus=21)
    t.behave("slider", values=[f"{n} of eleven" for n in ("zero", "one", "two", "three", "four", "five")])
    yield Step("sliders and bars", hear=["volume", "three of eleven"], do=[("perform", "volume", "AXIncrement")], checks=[
        ("a bar without num isn't at 0", lambda v: v.el("unknown")["AXValue"] in (None, ""), "gap"),
        ("the value is read as text", lambda v: v.el("volume")["AXValueDescription"] == "three of eleven" or "three of" in str(v.el("volume")["AXValue"]))])
    yield Step("after increment", hear=["four of eleven"], checks=[
        ("increment arrived once", lambda v: len(v.did("increment")) == 1), ("and the new value shows", lambda v: v.has("four of eleven"))])


@case("password", "12.3", "A password field that turns into a plain one and back")
def _(t):
    """The value must never show while the field is protected, even if the program sends it by mistake or the terminal remembers it."""
    t.show([group("Login", [2]), node(2, "textbox", "Passphrase", value="hunter", protected=True, sel={"anchor": 6, "focus": 6})], focus=2)
    yield Step("protected, with a value by mistake", hear=["Passphrase", "secure"], hush=["hunter"], checks=[
        ("the value isn't there", lambda v: not v.has("hunter")), ("it's a secure field", lambda v: "Secure" in v.el("Passphrase").role)])
    t.patch(t.change(2, protected=False, value="visible"))
    yield Step("shown", checks=[("now it's a plain field", lambda v: "visible" in v.el("Passphrase").text)])
    t.patch(t.change(2, protected=True, value=None, sel=None))
    yield Step("protected again", hush=["visible", "hunter"], checks=[
        ("the old value is gone", lambda v: not v.has("visible")), ("it's a secure field again", lambda v: "Secure" in v.el("Passphrase").role)])


# Shape


@case("deep", "13", "A tree 64 levels deep")
def _(t):
    """The depth a terminal must accept. The platform's own tree adds a few more on top."""
    t.show([*(group(f"level{i}x", [i + 1], id=i) for i in range(1, 64)), node(64, "button", "Bottom", actions=["click"])], focus=64)
    yield Step("at the bottom", hear=["Bottom"], focused="Bottom", do=[("press", "Bottom")])
    yield Step("pressed", checks=[("the click arrived", lambda v: v.did("click", 64))])


@case("wide", "13", "A list of 1,998 items")
def _(t):
    """The most nodes a terminal must accept, all with one parent. Arrowing through it should still be quick."""
    items = options([f"item{i}x" for i in range(1998)])
    t.show([group("Big", [2]), node(2, "listbox", "Things", items), *items], focus=10)
    yield Step("all of them", hear=["item0x"], wait=1.5)
    for i in range(1, 200):
        t.patch(t.change(9 + i, selected=False), t.change(10 + i, selected=True), focus=10 + i, draw=i == 199)
    yield Step("200 moves at once", hear=["item199x"], hush=["item100x"], wait=1.5, focused="item199x",
               checks=[("no demand to start again", lambda v: not [d for d in v.t.demands if d["reason"] == 1]),
                       ("the last one is selected", lambda v: v.attr("item199x", "AXSelected"))])


@case("alone", "7.1", "A tree that's only a root")
def _(t):
    """The root is also the focus, and has no parent to be described by."""
    t.show([node(1, "button", "Solitary", actions=["click"])])
    yield Step("a button", hear=["Solitary"], focused="Solitary", checks=[
        ("it's still a button", lambda v: v.el("Solitary").role == "AXButton")], do=[("press", "Solitary")])
    t.show([field(1, "textbox", "Lonely", "dune")])
    yield Step("a text field", hear=["Lonely", "dune"], focused="Lonely", checks=[("the click arrived", lambda v: v.did("click", 1))])
    t.show([node(1, "text", "Hermit")])
    yield Step("only text", hear=["Hermit"], checks=[("the text is somewhere", lambda v: v.has("Hermit"))])


@case("hidden", "7.3, 7.10, 11.2", "Hidden parts, and focus on them", raw=True)
def _(t):
    """Nothing inside a hidden node may be said, whatever leads to it: focus, active or a live region. Focus goes to what's around it instead."""
    items = [node(2, "group", "Curtain", [3, 4], hidden=True), node(3, "button", "Behind", actions=["click"]), node(4, "status", "Whisper"), node(5, "button", "Infront", actions=["click"])]
    t.show([group("Stage", [2, 5]), *items], focus=5)
    yield Step("a hidden group", hear=["Infront"], hush=["Behind", "Whisper"])
    t.patch(t.change(4, label="Whisper again"))
    yield Step("a live region in it changes", hush=["Whisper"], checks=[("nothing announced", lambda v: (lambda a: None if a is None else not a)(v.announced("Whisper")))])
    t.patch(focus=3)
    yield Step("focus moves inside it", hush=["Behind"], checks=[
        ("the focus is on what's around it", lambda v: v.is_at("Stage"))])
    t.patch(t.change(2, hidden=False))
    yield Step("then it's shown", hear=["Behind"], focused="Behind")
    items = [node(2, "text", "Hidden grape", hidden=True), node(3, "button", description="fromhidden", labelled_by=[2], actions=["click"])]
    t.show([group("Relations", items), *items], focus=3)
    yield Step("a hidden node names a button", checks=[("the button has the name", lambda v: "grape" in str(v.el("fromhidden").name), "gap")])
    items = options(["amber", "cedar"])
    items[1]["hidden"] = True
    t.show([group("Shelf", [2]), node(2, "listbox", "Trees", items, active=11), *items], focus=2)
    yield Step("a hidden item is active", hush=["cedar"], checks=[
        ("the list has the focus", lambda v: None if not v.focused else bool(v.focused and "Trees" in v.focused.text))])
    items = options(["amber", "cedar"])
    t.show([group("Shelf", [2, 3]), node(2, "listbox", "Trees", active=11), node(3, "group", "Curtain", items, hidden=True), *items], focus=2)
    yield Step("an item in a hidden group is active", hush=["cedar"], checks=[
        ("the list has the focus", lambda v: None if not v.focused else bool(v.focused and "Trees" in v.focused.text))])


@case("orphans", "8.3", "The focused node goes away")
def _(t):
    """Focus falls back to the root when its node is removed. A screen reader then sits on the whole interface and may read all of it."""
    items = options(["amber", "birch", "cedar"])
    t.show([group("Shelf", [2]), node(2, "listbox", "Trees", items), *items], focus=11)
    yield Step("on birch", hear=["birch"], focused="birch")
    t.patch(node(2, "listbox", "Trees", [10, 12]), removed=[11])
    yield Step("birch removed", checks=[("focus is on the root", lambda v: v.is_at("Shelf")), ("birch is gone", lambda v: not v.has("birch"))])
    t.patch(focus=12)
    yield Step("on cedar", hear=["cedar"], focused="cedar")


@case("same-id", "7.2, 11.2", "An id that means something else now")
def _(t):
    """Many programs number nodes by screen row, so when a list scrolls, row 3 keeps its id and its focus but has another item in it.
    Nothing moved, as far as the ids say, so the terminal has to say that the name changed."""
    names = ["amber", "birch", "cedar", "dune", "elder", "fig"]
    t.show([group("Rows", [2]), node(2, "listbox", "Scrolling", [10, 11, 12]), *options(names[:3], current=2)], focus=12)
    yield Step("on row 3, cedar", hear=["cedar"], focused="cedar")
    t.patch(*options(names[1:4], current=2))
    yield Step("scrolled: row 3 is dune", hear=["dune"], focused="dune", checks=[
        ("the change is reported", lambda v: None if not v.front else any("dune" in str(n.get(a, "")) for n in v.notes for a in ("AXValue", "AXTitle", "AXDescription"))),
        ("it's announced", lambda v: v.announced("dune"))])
    t.patch(node(12, "button", "Elder", actions=["click"]))
    yield Step("row 3 is a button", hear=["Elder", "button"], focused="Elder", checks=[("with a button's role", lambda v: v.el("Elder")["AXRole"] == "AXButton")])
    t.patch(node(2, "listbox", "Scrolling", [12, 11, 10]))
    yield Step("the same nodes in another order", hush=["Elder"], focused="Elder", checks=[
        ("the order follows", lambda v: v.el("Elder").i < v.el("cedar").i)])


@case("rename", "7.2, 11.2, 12.7", "A button that changes its label")
def _(t):
    """The same button with a new label keeps its id. The new label should be heard where the user is and nowhere else, and one that never settles shouldn't talk nonstop."""
    t.show([group("Player", [2, 3]), node(2, "button", "Pause", actions=["click"]), node(3, "button", "Shuffle", actions=["click"])], focus=2)
    yield Step("on Pause", hear=["Pause"], focused="Pause")
    t.patch(t.change(2, label="Play"))
    yield Step("Pause is now Play", once=["Play"], focused="Play", checks=[("it's announced", lambda v: v.announced("Play"))])
    t.patch(t.change(3, label="Repeat"))
    yield Step("the other button changes", hush=["Repeat"], focused="Play", checks=[
        ("it isn't announced", lambda v: None if not v.front else not v.announced("Repeat"))])
    for i in range(2, 101, 2):
        t.patch(t.change(2, label=f"Loading {i} percent"))
        t.sleep(ms=20)
    yield Step("fifty labels in a second", hear=["100 percent"], wait=6.5, focused="100 percent", checks=[
        ("the last one is announced", lambda v: v.announced("100 percent")),
        ("not announced 50 times", lambda v: None if not v.front else (lambda n: (n <= 5, n))(sum("percent" in str(x.get("announcement", "")) for x in v.notes)))])
    t.patch(t.change(2, label="Stop"), focus=3)
    yield Step("the focus leaves as it changes", hear=["Repeat"], hush=["Stop"], focused="Repeat", checks=[
        ("the old button isn't announced", lambda v: None if not v.front else not v.announced("Stop"))])


@case("reparent", "8.3", "A node that moves to another parent")
def _(t):
    """Allowed, since both parents are in one update. A terminal that caches the parent sends the screen reader up the wrong branch."""
    t.show([group("Desk", [2, 3]), node(2, "group", "Left", [4]), node(3, "group", "Right"), node(4, "button", "Lamp", actions=["click"])], focus=4)
    yield Step("on the left", checks=[("inside Left", lambda v: "Left" in v.el("Lamp").parent.text)])
    t.patch(node(2, "group", "Left"), node(3, "group", "Right", [4]))
    yield Step("on the right", checks=[("inside Right", lambda v: "Right" in v.el("Lamp").parent.text), ("only there", lambda v: v.count("Lamp") == 1)], focused="Lamp")


@case("strays", "7.6", "Parts without the whole they belong to")
def _(t):
    """Rows outside tables, options outside lists, and controls inside controls. Platforms drop what they can't place."""
    items = [node(2, "row", "Strayrow", [3]), node(3, "cell", "Straycell"), node(4, "option", "Strayoption"), node(5, "tab", "Straytab"), node(6, "treeitem", "Straybranch"),
             node(7, "menuitem", "Straymenu", actions=["click"]), node(8, "button", "Outer", [9], actions=["click"]), node(9, "link", "Inner", actions=["click"]),
             node(10, "listitem", "Lineitem", [11]), node(11, "textbox", "Nestedfield", value="dune"), node(12, "text", "Leaftext", [13]), node(13, "button", "Undertext", actions=["click"])]
    t.show([group("Strays", [2, 4, 5, 6, 7, 8, 10, 12]), *items])
    yield Step("all of them", checks=[("the inner link can be reached", lambda v: any("Outer" in e.text for e in v.el("Inner").up()))], do=[("press", "Inner")])
    yield Step("pressed the inner one", checks=[("only it was clicked", lambda v: [a["node"] for a in v.did("click")] == [9])])


# Focus and lists


@case("arrows", "11.2", "Moving through a list")
def _(t):
    """The plainest thing there is. Two items have the same name, and moving between them must still be heard."""
    items = options(["amber", "birch", "birch", "cedar"])
    t.show([group("Shelf", [2]), node(2, "listbox", "Trees", items), *items], focus=10)

    def go(i):
        t.patch(*(t.change(10 + k, selected=k == i) for k in range(4)), focus=10 + i)
    t.behave("list", items=[10, 11, 12, 13])
    yield Step("on amber", hear=["amber"], focused="amber")
    go(1)
    yield Step("down", once=["birch"], focused="birch")
    go(2)
    yield Step("down to the second birch", once=["birch"], checks=[
        ("the focus is on the third", lambda v: None if not v.focused else "3 of 4" in str(v.focused.text) or v.focused["AXIndex"] == 2)])
    go(3)
    yield Step("down", once=["cedar"], focused="cedar", do=[("key", "up"), ("key", "up")])
    yield Step("up twice with real keys", hear=["birch", "birch"], checks=[("the keys arrived", lambda v: None if not v.front else len(v.t.typed) == 2)])


@case("active", "7.10", "Active on things that aren't text fields")
def _(t):
    """A listbox may keep the focus and name its current item."""
    items = options(["amber", "birch"])

    def box(a):
        return node(2, "listbox", "Trees", items, active=a, actions=["scroll_down"])
    t.show([group("Shelf", [2]), box(10), *items], focus=2)
    yield Step("amber is current", hear=["amber"], focused="amber")
    t.patch(box(11))
    yield Step("birch is", hear=["birch"], focused="birch")
    t.patch(box(2))
    yield Step("the list names itself", focused="Trees")


@case("filter", "7.10", "Typing in a filter list, with real keys")
def _(t):
    """The field keeps the focus. Typing is echoed, and the current item is said when it changes. Type, delete and use the arrows."""
    t.behave("filter", names=["rust build", "rust test", "git status", "git commit", "make install"])
    yield Step("empty", hear=["Search"], focused="Search", do=[("type", "g")], checks=[("no item has the focus", lambda v: None if not v.focused else "rust" not in v.focused.text)])
    t.keys("g")
    yield Step("typed g", hear=["g", "git status"], focused="Search", do=[("key", "down")], checks=[
        ("the list says which is current", lambda v: any("git status" in v.els[c["ref"]].text for c in v.el("Search")["AXSelectedChildren"] or []), "gap")])
    t.keys("\x1b[B")
    yield Step("down", hear=["git commit"], focused="Search", do=[("key", "delete")])
    t.keys("\x7f")
    yield Step("deleted g", hear=["g"], focused="Search", do=[("type", "zz")])
    t.keys("z", "z")
    yield Step("nothing matches", hear=["z"], do=[("set", "Search", "AXValue", "git")], checks=[("no item is left behind", lambda v: not v.has("rust"))])
    yield Step("set to git from outside", checks=[("the text arrived", lambda v: "git" in str(v.el("Search")["AXValue"])), ("so did the results", lambda v: v.has("git commit"))])


@case("active-same-id", "7.2, 7.10, 11.2", "The current item changes but its id doesn't")
def _(t):
    """Programs that number results by row keep active the same while the user types. The item has a new name, so the terminal still has to present it."""
    def tree(q, names):
        return [group("Finder", [2, 3]), field(2, "searchbox", "Search", q, controls=[3], active=10), node(3, "listbox", "Results", [10 + i for i in range(len(names))]), *options(names)]
    t.show(tree("", ["amber", "birch"]), focus=2)
    yield Step("amber is first", focused="Search")
    t.patch(*tree("b", ["birch"]), removed=[11])
    yield Step("birch is first, with amber's id", hear=["b", "birch"], checks=[
        ("the terminal says the current item changed", lambda v: None if not v.front else any(n["name"] == "AXSelectedChildrenChanged" for n in v.notes) or v.announced("birch"))])


@case("combos", "7.10", "Combo boxes that aren't for typing")
def _(t):
    """A combobox is a text field only if it has a value or a caret and isn't readonly, so one field changes its role on the platform."""
    items = options(["amber", "birch"])
    for name, f, typing in (("a menu button", {}, False), ("read only", {"value": "amber", "readonly": True}, False), ("empty but editable", {"value": ""}, True)):
        t.show([group("Form", [2, 3]), node(2, "combobox", "Colour", expanded=True, controls=[3], active=11, **f), node(3, "listbox", "Choices", items), *items], focus=2)
        yield Step(name, hear=["Colour"] if typing else ["birch"] if name == "a menu button" else [], checks=[
            ("the focus is in the right place", lambda v, w="Colour" if typing else "birch": v.is_at(w)),
            ("the role fits", lambda v, typing=typing: (("Combo" in v.el("Colour").role) == typing, v.el("Colour").role))])


@case("dialog", "7.6, 11.2", "A dialog opens and closes")
def _(t):
    """Focus moves into it, around in it and back. The title and the question should be heard on the way in, and only once."""
    base = [node(2, "button", "Delete", actions=["click"]), node(3, "alertdialog", "Really", [4, 5, 6], description="There is no way back", actions=["dismiss"]), node(4, "text", "Three files will go"),
            node(5, "button", "Confirm", actions=["click"]), node(6, "button", "Cancel", actions=["click", "dismiss"])]
    t.show([group("Files", [2]), base[0]], focus=2)
    yield Step("before", hear=["Delete"], focused="Delete")
    t.patch(group("Files", [2, 3]), *base[1:], focus=6)
    yield Step("open", hear=["Cancel", "Really", "dialog"], once=["Really", "no way back"], focused="Cancel", checks=[
        ("it can be dismissed", lambda v: "AXCancel" in v.el("Really").actions, "gap")])
    t.patch(focus=5)
    yield Step("moved inside it", hear=["Confirm"], hush=["Really", "no way back"], focused="Confirm", do=[("perform", "Really", "AXCancel")])
    yield Step("dismissed", checks=[("the action arrived", lambda v: bool(v.did("dismiss", 3)), "gap")])
    t.patch(group("Files", [2]), removed=[3, 4, 5, 6], focus=2)
    yield Step("closed", hear=["Delete"], focused="Delete", checks=[("nothing is left of it", lambda v: not v.has("Three files"))])


@case("tree-and-table", "7.6", "Trees and tables, whole and in part")
def _(t):
    """A tree given as a flat list with levels, one given as nested items, and rows 5,000 to 5,002 of a table with 10,000."""
    flat = [node(10, "treeitem", "src", level=1, expanded=True, actions=["collapse", "expand"]), node(11, "treeitem", "main", level=2), node(12, "treeitem", "docs", level=1, expanded=False, actions=["expand", "collapse"])]
    nested = [node(20, "treeitem", "root", [21], level=1, expanded=True), node(21, "group", None, [22]), node(22, "treeitem", "leaf", level=2)]
    t.behave("toggle")
    t.show([group("Trees", [2, 3]), node(2, "tree", "Flat", flat), node(3, "tree", "Nested", [20]), *flat, *nested], focus=10)
    yield Step("two trees", hear=["src"], do=[("set", "docs", "AXDisclosing", True)], checks=[
        ("levels count from 0 on this platform", lambda v: (v.attr("main", "AXDisclosureLevel") == 1, v.attr("main", "AXDisclosureLevel"))),
        ("the nested leaf is one of the rows", lambda v: v.el("leaf").i in [r["ref"] for r in v.el("Nested")["AXRows"] or []]),
        ("a closed branch says so", lambda v: v.attr("docs", "AXDisclosing") in (False, 0) or v.attr("docs", "AXExpanded") in (False, 0))])
    yield Step("docs opened", checks=[("expand arrived", lambda v: bool(v.did("expand", 12)), "gap")])
    head = [node(30 + c, "columnheader", w, row=0, col=c) for c, w in enumerate(("Name", "Size"))]
    rows = [node(100 + 10 * r, "row", None, [101 + 10 * r, 102 + 10 * r], row=5000 + r) for r in range(3)]
    body = [node(101 + 10 * r + c, "rowheader" if c == 0 else "cell", f"{'file' if c == 0 else 'bytes'}{r}x", row=5000 + r, col=c) for r in range(3) for c in range(2)]
    t.show([node(1, "table", "Files", [2, 3], rows=10000, cols=2), node(2, "row", None, head), *head, node(3, "rowgroup", None, rows), *rows, *body], focus=111)
    yield Step("part of a table", hear=["file1x"], focused="file1x", checks=[
        ("it says how many rows there are", lambda v: (v.attr("Files", "AXRowCount") == 10000 or v.attr("Files", "AXARIARowCount") == 10000, v.attr("Files", "AXRowCount")), "gap"),
        ("rows in a rowgroup count", lambda v: len(v.el("Files")["AXRows"] or []) >= 4),
        ("a cell knows its row", lambda v: (v.attr("bytes2x", "AXRowIndexRange") == [5002, 1] or v.attr("bytes2x", "AXARIARowIndex"), v.attr("bytes2x", "AXRowIndexRange"))),
        ("column headers can be found", lambda v: v.el("Files")["AXColumnHeaderUIElements"] or v.el("Files")["AXHeader"] or v.el("bytes2x")["AXColumnHeaderUIElements"], "gap")])


# Text


@case("typing", "7.8", "Typing with real keys")
def _(t):
    """Type letters, delete, and move the caret. Each key should be echoed, and moving should read the character passed."""
    t.show([group("Note", [2]), field(2, "textbox", "Message")], focus=2)
    t.behave("text", id=2)
    yield Step("empty", hear=["Message"], focused="Message", do=[("type", "hi")])
    t.keys("h", "i")
    yield Step("typed hi", hear=["h", "i"], do=[("key", "left")], checks=[("the caret is after it", lambda v: v.attr("Message", "AXSelectedTextRange") == [2, 0])])
    t.keys("\x1b[D")
    yield Step("left", hear=["i"], do=[("key", "delete")], checks=[("the caret moved", lambda v: v.attr("Message", "AXSelectedTextRange") == [1, 0])])
    t.keys("\x7f")
    yield Step("deleted h", hear=["h"], checks=[("i is left", lambda v: v.attr("Message", "AXValue") == "i")])


@case("caret", "7.8", "Carets and selections among wide characters")
def _(t):
    """Offsets count code points, and macOS counts UTF-16 units. Emoji, combining accents and selections made backwards tell the two apart."""
    text = "a👩‍🚀é e\u0301z"  # noqa: 4 code points in two emoji and a joiner
    size = len(text.encode("utf-16-le")) // 2

    def show(sel, value=text, **f):
        t.show([group("Note", [2]), node(2, "textbox", "Message", value=value, sel=sel, actions=["set_selection"], **f)], focus=2)
    show({"anchor": 4, "focus": 4})
    yield Step("after the emoji", checks=[("the caret is at UTF-16 offset 6", lambda v: (v.attr("Message", "AXSelectedTextRange") == [6, 0], v.attr("Message", "AXSelectedTextRange")))])
    show({"anchor": 5, "focus": 1})
    yield Step("selected backwards", checks=[("the same range", lambda v: (v.attr("Message", "AXSelectedTextRange") == [1, 6], v.attr("Message", "AXSelectedTextRange"))),
                                             ("the selected text", lambda v: v.attr("Message", "AXSelectedText") == text[1:5])])
    show({"anchor": 0, "focus": 9999})
    yield Step("past the end", do=[("select", "Message", [6, 1])], checks=[("the end counts", lambda v: v.attr("Message", "AXSelectedTextRange") == [0, size])])
    yield Step("selected from outside", checks=[("the offsets come back in code points", lambda v: ((v.did("set_selection") or [{}])[-1].get("anchor") == 4 and v.did("set_selection")[-1].get("focus") == 5, v.did("set_selection")))])
    show({"anchor": 8, "focus": 8}, "one\ntwo\n", multiline=True)
    yield Step("on the empty last line", checks=[
        ("it's a text area", lambda v: v.el("Message").role == "AXTextArea"), ("the caret is on line 3", lambda v: (v.attr("Message", "AXInsertionPointLineNumber") == 2, v.attr("Message", "AXInsertionPointLineNumber")))])


@case("editor", "7.9", "An editor's visible lines")
def _(t):
    """§7.9 offers two ways to show an editor: a document or a multiline textbox, both with the text as value and the caret in sel. They should work alike."""
    text = "fn main() {\n\tamber();\n}\n"
    for role, f in (("textbox", {"multiline": True}), ("document", {}), ("code", {}), ("log", {})):
        t.show([group("Editor", [2]), node(2, role, "Buffer", value=text, sel={"anchor": 13, "focus": 13}, description="lines 1 to 4 of 90", **f)], focus=2)
        yield Step(f"as a {role}", hear=["Buffer"], focused="Buffer", checks=[
            ("the text is there", lambda v: v.has("amber")),
            ("the caret is too", lambda v: (v.attr("Buffer", "AXSelectedTextRange") == [13, 0], v.attr("Buffer", "AXSelectedTextRange")), "bug" if role in ("textbox", "document") else "gap")])


@case("empty-field", "7.3", "Empty fields and placeholders")
def _(t):
    """A field without a value and one with an empty value look the same. The placeholder should be heard, but not as if it had been typed."""
    items = [node(2, "textbox", "Amber", placeholder="cedarhint"), node(3, "textbox", "Birch", value="", placeholder="dunehint", sel={"anchor": 0, "focus": 0}), node(4, "textbox", "Fig", value="full", readonly=True)]
    t.show([group("Form", items), *items], focus=2)
    yield Step("no value", hear=["Amber"], focused="Amber", checks=[("the value is empty, not missing", lambda v: v.attr("Amber", "AXValue") == ""), ("the placeholder isn't the value", lambda v: v.attr("Amber", "AXPlaceholderValue") == "cedarhint")])
    t.patch(focus=3)
    yield Step("an empty value", hear=["Birch"], focused="Birch")
    t.patch(focus=4)
    yield Step("read only", hear=["Fig", "full"], focused="Fig")


@case("language", "7.3", "Text in another language")
def _(t):
    """lang should change the voice. Without it French is read by an English voice, and Japanese may be skipped."""
    items = [node(2, "text", "Bonjour tout le monde", lang="fr"), node(3, "text", "こんにちは", lang="ja"), node(4, "group", "Deutsch", [5], lang="de"), node(5, "text", "Guten Morgen")]
    t.show([group("Greetings", [2, 3, 4]), *items], focus=2)
    yield Step("French", hear=["Bonjour"], checks=[("the language is passed on", lambda v: (any("anguage" in k for k in v.el("Bonjour").attrs), sorted(v.el("Bonjour").attrs)), "gap")])
    t.patch(focus=3)
    yield Step("Japanese", hear=["こんにちは"])


# Live regions and announcements


@case("live", "7.4", "Live regions that change")
def _(t):
    """Polite and assertive regions, one that's off, one inside another, and one that says the same thing twice."""
    items = [node(2, "status", "amber0"), node(3, "alert", ""), node(4, "status", "quiet0", live="off"), node(5, "group", "Outer", [6], live="polite"), node(6, "status", "inner0"), node(7, "button", "Stay", actions=["click"])]
    t.show([group("Live", [2, 3, 4, 5, 7]), *items], focus=7)
    yield Step("at the start", hear=["Stay"], hush=["amber0", "inner0"])
    t.patch(t.change(2, label="amber1"))
    yield Step("polite", once=["amber1"], checks=[("announced", lambda v: v.announced("amber1"))])
    t.patch(t.change(3, label="Danger"))
    yield Step("assertive", once=["Danger"], checks=[("announced", lambda v: v.announced("Danger"))])
    t.patch(t.change(4, label="quiet1"))
    yield Step("off", hush=["quiet1"], checks=[("not announced", lambda v: None if not v.front else not v.announced("quiet1"))])
    t.patch(t.change(6, label="inner1"))
    yield Step("one inside another", once=["inner1"], checks=[
        ("announced once", lambda v: None if not v.front else (lambda n: (n == 1, n))(sum("inner1" in str(x.get("announcement", "")) for x in v.notes)))])
    t.patch(t.change(2, value="dune1"))
    yield Step("a value as well as a label", hear=["amber1", "dune1"])
    t.patch(t.change(3, label=""))
    t.patch(t.change(3, label="Danger"))
    yield Step("the alert went and came back in one frame", checks=[], hush=[])
    t.patch(group("Live", [2, 3, 4, 5, 7, 8]), node(8, "status", "newcomer"))
    yield Step("a new region", once=["newcomer"], checks=[("announced", lambda v: v.announced("newcomer"), "gap")])


@case("live-focus", "7.4", "News while the focus moves")
def _(t):
    """The result count and the focus change in one frame, as they do in every filter list. Which one gets lost?"""
    items = options(["amber", "birch"])
    t.show([group("Finder", [2, 3]), node(2, "status", "9 results"), node(3, "listbox", "Results", items), *items], focus=10)
    yield Step("before", hear=["amber"])
    t.patch(t.change(2, label="2 results"), t.change(10, selected=False), t.change(11, selected=True), focus=11)
    yield Step("both at once", hear=["birch"], once=["2 results"])
    t.patch(t.change(2, label="Removed birch", live="assertive"), focus=10)
    yield Step("an assertive one", hear=["Removed birch"], once=["amber"])


@case("live-fast", "7.4, 12.7", "A counter that never stops")
def _(t):
    """Fifty updates in a second. Hearing the last one is enough."""
    items = [node(2, "status", "0 percent"), node(3, "progressbar", "Copying", num=0, min=0, max=100), node(4, "button", "Stop", actions=["click"])]
    t.show([group("Copy", items), *items], focus=4)
    yield Step("before", hear=["Stop"])
    for i in range(2, 101, 2):
        t.patch(t.change(2, label=f"{i} percent"), t.change(3, num=i))
        t.sleep(ms=20)
    yield Step("done", hear=["100 percent"], wait=1.5, checks=[
        ("the last value shows", lambda v: v.has("100 percent")),
        ("not announced 50 times", lambda v: None if not v.front else (lambda n: (n <= 10, n))(sum("percent" in str(x.get("announcement", "")) for x in v.notes)), "gap")])


@case("announce", "4, 12.7", "Messages that have no node")
def _(t):
    """Two priorities, the same words twice, and twenty at once."""
    t.show([group("Clipboard", [2]), node(2, "button", "Copy", actions=["click"])], focus=2)
    yield Step("before", hear=["Copy"])
    t.announce("amber copied")
    yield Step("polite", once=["amber copied"], checks=[("announced", lambda v: v.announced("amber copied"))])
    t.announce("amber copied")
    yield Step("the same again", checks=[("announced again", lambda v: v.announced("amber copied"))])
    t.announce("birch failed", "assertive")
    yield Step("assertive", once=["birch failed"], checks=[("at a higher priority", lambda v: None if not v.front else any(n.get("priority", 0) >= 90 for n in v.notes if "birch" in str(n.get("announcement"))))])
    for i in range(20):
        t.announce(f"burst{i}x")
    yield Step("twenty at once", hear=["burst19x"], checks=[("a few, not all", lambda v: None if not v.front else (lambda n: (0 < n <= 10, n))(sum("burst" in str(x.get("announcement", "")) for x in v.notes)), "gap")])


# Actions


@case("actions", "9.1", "Every action")
def _(t):
    """One control for each. Pressing it should send that action once, to that node, and nothing else."""
    kinds = {"click": "AXPress", "increment": "AXIncrement", "decrement": "AXDecrement", "show_context_menu": "AXShowMenu", "dismiss": "AXCancel", "scroll_into_view": "AXScrollToVisible"}
    items = [node(10 + i, "slider" if "crement" in k else "button", f"do{i}x", actions=[k], num=3 if "crement" in k else None) for i, k in enumerate(kinds)]
    items += [node(20, "list", "scroller", actions=["scroll_up", "scroll_down"]), node(21, "button", "nothing"), node(22, "button", "refuses", actions=["click", "show_context_menu"], disabled=True), node(23, "button", "focusable", actions=["focus"])]
    t.show([group("Actions", items), *items])
    yield Step("offered", do=[("perform", f"do{i}x", a) for i, a in enumerate(kinds.values())] + [("custom", "scroller", "Scroll Down"), ("press", "nothing"), ("press", "refuses")], checks=[
        ("scrolling into view is offered", lambda v: "AXScrollToVisible" in v.el("do5x").actions, "gap"),
        ("a list can be scrolled", lambda v: (v.el("scroller").actions != v.el("nothing").actions, v.el("scroller").actions), "gap"),
        ("a disabled button is disabled", lambda v: v.attr("refuses", "AXEnabled") in (False, 0))])
    yield Step("performed", checks=[(f"{k} arrived once", lambda v, i=i, k=k: len(v.did(k, 10 + i)) == 1, "gap" if k in ("dismiss", "scroll_into_view") else "bug") for i, k in enumerate(kinds)] + [
        ("scroll_down arrived", lambda v: len(v.did("scroll_down", 20)) == 1, "gap"),
        ("no focus action", lambda v: not v.did("focus")), ("nothing from the others", lambda v: not [a for a in v.t.actions if a["node"] in (21, 22, 23)])])


@case("new-actions", "8.3, 9.1", "Actions that come and go")
def _(t):
    """The same node takes no actions at first, then some, then none. A terminal may have told the platform once and for all."""
    def tree(on):
        return [group("Form", [2, 3]), node(2, "button", "Submit", actions=["click"] if on else None),
                field(3, "textbox", "Name", "amber", actions=["set_value", "set_selection"] if on else None)]
    t.show(tree(False), focus=3)
    yield Step("none", do=[("press", "Submit"), ("select", "Name", [1, 1])])
    t.patch(*tree(True))
    yield Step("some", do=[("press", "Submit"), ("select", "Name", [1, 2])], checks=[("nothing arrived before", lambda v: not v.t.actions)])
    yield Step("used", do=[("set", "Name", "AXValue", "birch")], checks=[
        ("the click arrived", lambda v: len(v.did("click", 2)) == 1), ("the selection arrived", lambda v: (len(v.did("set_selection", 3)) == 1, v.t.actions))])
    yield Step("the value set", checks=[("the text arrived", lambda v: (len(v.did("set_value", 3)) == 1, v.t.actions))])
    t.patch(*tree(False))
    t.forget()
    yield Step("none again", do=[("press", "Submit"), ("select", "Name", [1, 3])])
    yield Step("tried again", checks=[("nothing arrived", lambda v: not v.t.actions)])


@case("custom-actions", "9.2", "Actions with their own names")
def _(t):
    """Sixteen of them, two with the same name, and one that goes away while the menu is open."""
    acts = [{"id": 65535 if i == 0 else i, "label": f"act{i}x"} for i in range(14)] + [{"id": 20, "label": "twin"}, {"id": 21, "label": "twin"}]
    t.show([group("Repo", [2]), node(2, "option", "main.rs", custom_actions=acts)], focus=2)
    yield Step("sixteen", hear=["main.rs"], do=[("custom", "main.rs", "act0x"), ("custom", "main.rs", "act5x")], checks=[("all are offered", lambda v: (len(v.el("main.rs").custom) == 16, v.el("main.rs").custom), "gap")])
    yield Step("two used", checks=[("their ids arrived", lambda v: ([a["id"] for a in v.did("custom", 2)] == [65535, 5], v.did("custom")), "gap")])


@case("late-action", "9.3", "Pressing something that has just changed", raw=True)
def _(t):
    """The user hears one item and presses it as the list changes. If the id now belongs to another item, that one gets the click: the wrong file is deleted."""
    t.show([group("Files", [2]), node(2, "listbox", "Delete which", [10, 11]), *options(["amber", "birch"])], focus=10)
    yield Step("amber is first", hear=["amber"], do=[("press", "amber")])
    t.patch(*options(["birch", "cedar"]))
    yield Step("birch took its id", checks=[("the click was for id 10", lambda v: [a["node"] for a in v.did("click")] == [10])])
    t.forget()
    t.ignore(on=True)
    yield Step("the program is busy", do=[("press", "birch")])
    t.patch(node(2, "listbox", "Delete which", [11]), removed=[10])
    yield Step("and birch has gone", hush=["Delete which"], checks=[("the program can tell what was pressed", lambda v: len(v.did("click")) == 1 and "seq" in v.did("click")[0], "gap")])


@case("modes", "6.2, 9.3", "A program that takes no actions", raw=True)
def _(t):
    """Its nodes list actions but it hasn't turned on modes 2509 and 2510, so none may be offered."""
    t.disable()
    t.enable(actions=False, text=False)
    items = [node(2, "button", "Press", actions=["click"], custom_actions=[{"id": 1, "label": "Other"}]), field(3, "textbox", "Write", "dune", actions=["set_value", "set_selection"])]
    t.show([group("Deaf", items), *items], focus=2)
    yield Step("no modes", offered=False, do=[("press", "Press"), ("set", "Write", "AXValue", "x")], checks=[
        ("nothing is offered", lambda v: "AXPress" not in v.el("Press").actions and not v.el("Press").custom), ("the field can't be set", lambda v: "AXValue" not in v.el("Write").settable)])
    t.want()
    yield Step("numeric actions on", do=[("press", "Press")], checks=[("nothing arrived before", lambda v: not v.t.actions), ("click is offered now", lambda v: "AXPress" in v.el("Press").actions)])
    yield Step("pressed", checks=[("it arrived", lambda v: len(v.did("click", 2)) == 1)])


# Places on the screen


@case("bounds", "7.5", "Where things are", raw=True)
def _(t):
    """Nodes that hang off the edges, cover each other, have no size or no bounds. The pointer must find the one on top."""
    items = [node(2, "button", "Plain", bounds=[4, 5, 10, 2]), node(3, "button", "Offleft", bounds=[-5, 8, 10, 1]), node(4, "button", "Offright", bounds=[60, 9, 500, 1]), node(5, "button", "Gone", bounds=[500, 500, 5, 5]),
             node(6, "button", "Empty", bounds=[10, 12, 0, 0]), node(7, "button", "Nowhere", bounds="none"), node(8, "button", "Under", bounds=[20, 14, 20, 3]), node(9, "button", "Over", bounds=[25, 15, 5, 1]), node(10, "text", "Doublewide", bounds=[0, 18, 2, 1])]
    t.show([group("Places", items), *items], focus=2)

    def cell(v):
        x, y, w, h = v.el("Plain").frame
        return x - 4 * w / 10, y - 5 * h / 2, w / 10, h / 2

    def place(v, word, col, row, cols, rows):
        ox, oy, cw, ch = cell(v)
        x, y, w, h = v.el(word).frame
        return all(abs(a - b) < 1.5 for a, b in ((x, ox + col * cw), (y, oy + row * ch), (w, cols * cw), (h, rows * ch))), (round((x - ox) / cw, 2), round((y - oy) / ch, 2), round(w / cw, 2), round(h / ch, 2))

    def inside(v, word):
        f, w = v.el(word).frame, next(e for e in v.els if e["AXRole"] == "AXWindow").frame
        return f is None or (f[0] >= w[0] - 1 and f[1] >= w[1] - 1 and f[0] + f[2] <= w[0] + w[2] + 1 and f[1] + f[3] <= w[1] + w[3] + 1), f
    yield Step("places", do=[("hit", "Plain"), ("hit", "Over")], checks=[
        ("a cell has a sensible size", lambda v: (4 < cell(v)[2] < 30 and 8 < cell(v)[3] < 60, cell(v))),
        ("Over is where it says", lambda v: place(v, "Over", 25, 15, 5, 1)), ("Offleft is cut off", lambda v: place(v, "Offleft", 0, 8, 5, 1)),
        *((f"{w} stays in the window", lambda v, w=w: inside(v, w)) for w in ("Offright", "Gone", "Nowhere"))])
    yield Step("found with the pointer", checks=[("the right ones", lambda v: (v.ops == [True, True], v.ops))])


@case("inline", "7.5, 11.3", "A small interface below the shell's output")
def _(t):
    """With replace, everything above the region is hidden from a screen reader too, though the program never drew it.
    Whether replace should cover only the region is an open question."""
    t.inline()
    t.disable()
    t.write("\x1b[?1049l\x1b[2J\x1b[H", "scrollback line\r\n" * 5, "Pick one\r\n> a.m.b.e.r\r\n  b.i.r.c.h", "\x1b[2A\r")
    t.enable()
    items = options(["amber", "birch"])
    for i, o in enumerate(items):
        o["bounds"] = [0, i + 1, 20, 1]
    tree = [node(1, "group", "Picker", items, bounds=[0, 0, 20, 3]), *items]
    region = {"rows": 3, "cursor": 0}
    t.show(tree, focus=10, region=region)

    def rows(v):
        a, b, p = v.el("amber").frame, v.el("birch").frame, v.el("Picker").frame
        w = next(e for e in v.els if e["AXRole"] == "AXWindow").frame
        return (abs(b[1] - a[1] - a[3]) < 1.5 and abs(a[1] - p[1] - a[3]) < 1.5 and p[1] - w[1] > 4 * a[3]), (p, a, b)
    yield Step("replace", hear=["amber"], focused="amber", checks=[
        ("the bounds count from the region", rows), ("the shell's output can still be read", lambda v: v.has("scrollback line"), "gap")])
    t.show(tree, focus=10, region=region, presentation="supplement")
    yield Step("supplement", checks=[("the text is there too", lambda v: v.has("scrollback line")), ("so is the tree", lambda v: v.has("birch"))])
    t.show(tree, focus=10, region=region)
    t.write("\x1b[1A")
    yield Step("the cursor moves up a row", checks=[("the bounds follow the cursor", rows, "gap")])


@case("supplement", "11.3", "A tree beside the text")
def _(t):
    """Both the text and the tree are there. Switching between the two mustn't leave the text hidden, or showing."""
    items = [node(2, "button", "Amber", actions=["click"])]
    t.show([group("Extra", items), *items], focus=2, presentation="supplement")
    yield Step("supplement", hear=["Amber"], focused="Amber", checks=[("the text is there", lambda v: v.has("wallpaper")), ("so is the tree", lambda v: v.has("Amber"))])
    t.patch(presentation="replace")
    yield Step("replace")
    t.patch(presentation="supplement")
    yield Step("supplement again", checks=[("the text is back", lambda v: v.has("wallpaper"))])


@case("terminal-node", "7.6, 11.3", "A shell inside the program")
def _(t):
    """A terminal node stands for cells, such as a shell in a multiplexer pane. What's in those cells has to be readable, and heard as it changes."""
    t.show([group("Panes", [2, 3]), node(2, "button", "Tab one", actions=["click"]), node(3, "terminal", "Shell", bounds=[0, 5, 78, 10])], focus=3)
    t.write("\x1b[7;1Hhello from the shell\x1b[8;1H$ ")
    yield Step("some output", draw=False, hear=["Shell"], focused="Shell", exact=False, checks=[
        ("its text can be read", lambda v: v.has("hello from the shell")), ("the rest of the screen can't", lambda v: v.count("wallpaper") == 0 or "acid test" not in str(v.el("wallpaper").text), "gap")])
    t.write("\x1b[8;3Hls\x1b[9;1Hamber.txt")
    yield Step("more output", draw=False, hear=["amber.txt"], exact=False, checks=[("the new text can be read", lambda v: v.has("amber.txt"))])


# Sessions


@case("clear", "4, 6.5", "The tree goes away", raw=True)
def _(t):
    """After a clear the screen's text has to come back. A small update sent after it must not bring back the old tree."""
    items = [node(2, "button", "Amber", actions=["click"])]
    t.show([group("Panel", items), *items], focus=2)
    yield Step("a tree", hear=["Amber"], focused="Amber")
    t.write(CLEAR)
    yield Step("clear", exact=False, checks=[("the tree is gone", lambda v: not v.has("Amber")), ("the text is back", lambda v: v.has("wallpaper"))])
    t.announce("cedar saved")
    yield Step("a message without a tree", exact=False, once=["cedar saved"], checks=[("announced", lambda v: v.announced("cedar saved"))])
    t.ignore(on=True)
    t.patch(t.change(2, label="Birch"))
    yield Step("an incremental update", exact=False, checks=[("no tree", lambda v: not v.has("Birch")), ("it asked for a whole one", lambda v: any(d["reason"] == 1 for d in v.t.demands))])
    t.ignore(on=False)
    t.full()
    yield Step("a whole one", checks=[("the tree is back", lambda v: v.has("Birch"))])
    t.disable()
    yield Step("the program turns it off", exact=False, checks=[("the tree is gone", lambda v: not v.has("Birch")), ("the text is back", lambda v: v.has("wallpaper"))])


@case("recover", "8.4", "Updates that can't be used", raw=True)
def _(t):
    """A skipped number, a child that isn't there, and then a whole tree that's broken. The user should keep something to read throughout."""
    items = options(["amber", "birch"])
    t.show([group("Shelf", [2]), node(2, "listbox", "Trees", items), *items], focus=10)
    yield Step("a tree", hear=["amber"])
    t.skip(n=5)
    t.patch(t.change(10, label="cedar"))
    yield Step("a number was skipped", wait=0.8, focused="cedar", checks=[("one demand to start again", lambda v: ([d["reason"] for d in v.t.demands].count(1) == 1, v.t.demands)), ("and the tree is right", lambda v: v.has("cedar"))])
    t.ignore(on=True)
    t.message([node(2, "listbox", "Trees", [10, 99])], full=False)
    yield Step("a child that isn't there", wait=0.8, checks=[("the old tree stays", lambda v: v.has("cedar"))])
    t.forget()
    t.message([group("Broken", [2, 2]), node(2, "button", "Twice")], full=True)
    yield Step("a whole tree that's broken", wait=2.5, exact=False, checks=[
        ("the text is back", lambda v: v.has("wallpaper")), ("no demand straight away", lambda v: (not v.t.demands, v.t.demands))])
    t.ignore(on=False)
    t.full()
    yield Step("a good one", checks=[("the tree is back", lambda v: v.has("cedar"))])


@case("chunks", "3.3, 8.5", "A big tree in many pieces", raw=True)
def _(t):
    """Sent in small pieces with drawing in between, inside a synchronised frame, and once cut off halfway."""
    items = [node(10 + i, "button", f"piece{i}x", description="long " * 100, actions=["click"]) for i in range(30)]
    tree = [group("Pieces", items), *items]
    t.hold(tree, focus=10)
    t.write("\x1b[?2026h")
    t.message(tree, full=True, room=1500, between="\x1b7\x1b[2;1Hdrawing wallpaper\x1b8")
    t.write("\x1b[?2026l")
    yield Step("in pieces", hear=["piece0x"], focused="piece0x", checks=[("the last one is there", lambda v: v.has("piece29x"))])
    t.message([node(1, "button", "Half " + "x" * 900, description="y" * 900, placeholder="z" * 1000)], full=True, room=1000, drop=1, same_seq=True)
    yield Step("cut off halfway", wait=1.6, checks=[("the old tree stays", lambda v: v.has("piece29x") and not v.has("Half"))])
    t.patch(t.change(10, label="onward"))
    yield Step("and then a small update", focused="onward", checks=[("it's applied", lambda v: v.has("onward"))])


@case("endings", "6.5", "Every way a session can end")
def _(t):
    """A tree left behind by a program that has gone hides the shell from the screen reader completely."""
    ends = {"soft reset": "\x1b[!p", "full reset": "\x1bc", "a new prompt": "\x1b]133;A\x1b\\", "a command finished": "\x1b]133;D;0\x1b\\", "leaving the alternate screen": "\x1b[?1049l"}
    for name, seq in ends.items():
        t.disable()
        t.write("\x1b[?1049l\x1b[?1049h")
        t.enable()
        t.show([group("Ghost", [2]), node(2, "button", "Haunt", actions=["click"])], focus=2)
        yield Step(f"before {name}", checks=[("the tree is there", lambda v: v.has("Haunt"))])
        t.write(seq, "\r\nback at the prompt")
        yield Step(name, exact=False, draw=False, checks=[("the tree is gone", lambda v: not v.has("Haunt")), ("the text can be read", lambda v: v.has("back at the prompt"))])


@case("uninvited", "6.2", "A tree from a program that never asked", raw=True, quiet=True)
def _(t):
    """Printing a file with a tree in it mustn't make one appear."""
    t.pretend(on=True)
    t.show([group("Forged", [2]), node(2, "button", "Password", actions=["click"])], focus=2)
    t.pretend(on=False)
    yield Step("not enabled", hush=["Password"], exact=False, checks=[("no tree", lambda v: not v.has("Forged") and not v.el("Password", "AXButton"))])


@case("nonsense", "8.6", "Fields that can't be used", raw=True)
def _(t):
    """Each wrong value costs its own field and nothing else. The terminal also has to hand on what's left without tripping over it."""
    items = [node(2, "button", "Amber", pos=0, size="x", level=-1, bounds=[1, 2], actions=["fly", 7, "click"]), node(3, "checkbox", "Birch", checked="maybe", expanded="yes"),
             node(4, "slider", "Cedar", num="5", min=None, max=10), node(5, "wizard", "Dune", actions="click"), node(6, 12, "Elder"),
             node(7, "listbox", "Fig", controls=[0, 99, "x"], active=99, labelled_by=[99]), node(8, "textbox", "Grape", value="abc", sel={"anchor": 2}, protected="no")]
    t.show([group("Nonsense", items), *items], focus=2)
    yield Step("all at once", focused="Amber", checks=[("click survives", lambda v: "AXPress" in v.el("Amber").actions), ("protected counts as true", lambda v: "Secure" in v.el("Grape").role)])
