// The acid test, on the Go library. The README says what it's for and which
// keys it takes, and cases/record.py what each operation does.
package main

import (
	"bufio"
	_ "embed"
	"encoding/json"
	"flag"
	"fmt"
	"net"
	"os"
	"os/signal"
	"slices"
	"strconv"
	"strings"
	"syscall"
	"time"
	"unicode"
	"unicode/utf8"

	"github.com/osc508/go"
	"golang.org/x/term"
)

const leak = "wallpaper"

//go:embed cases.json
var casesJSON []byte

type op struct {
	Op       string          `json:"op"`
	Nodes    []node          `json:"nodes"`
	Focus    int             `json:"focus"`
	Top      map[string]any  `json:"top"`
	Removed  []int           `json:"removed"`
	Draw     *bool           `json:"draw"`
	Text     json.RawMessage `json:"text"` // what to announce, or whether to take text actions
	Actions  bool            `json:"actions"`
	Priority osc508.Priority `json:"priority"`
	Data     string          `json:"data"`
	MS       int             `json:"ms"`
	Kind     string          `json:"kind"`
	Items    []int           `json:"items"`
	ID       int             `json:"id"`
	Names    []string        `json:"names"`
	Values   []string        `json:"values"`
	Keys     []keyPress      `json:"keys"`
	On       bool            `json:"on"`
	N        int             `json:"n"`
	Full     bool            `json:"full"`
	Room     int             `json:"room"`
	Between  string          `json:"between"`
	Drop     int             `json:"drop"`
	SameSeq  bool            `json:"same_seq"`
}

type testCase struct {
	ID, Title, Section, Why string
	Raw, Quiet              bool
	Steps                   []struct {
		Name, Summary string
		Draw          bool
		Ops           []op
	}
}

var cases []testCase

type program struct {
	allRaw bool // send every case without the library
	client *osc508.Client
	raw    bool // whether this case is
	// enabled is whether the terminal should have the tree.
	enabled bool

	at, step int
	title    string
	inline   bool
	picked   int

	order     []int // the ids of nodes, as they came
	nodes     map[int]node
	focus     int
	top       map[string]any
	behaviour op
	query     string
	current   int

	typed   []keyPress
	actions []noted
	demands []demand

	chunk, seq, group int
	session           string // the session's, for raw cases
	started           chan capabilities
	ignoring          bool
	stop              bool

	jobs chan func()
}

func write(parts ...string) { _, _ = os.Stdout.WriteString(strings.Join(parts, "")) }

func complain(err error) {
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
	}
}

func newProgram(allRaw bool) *program {
	p := &program{allRaw: allRaw, chunk: 4096, nodes: map[int]node{}, focus: 1, jobs: make(chan func(), 1024), started: make(chan capabilities, 64)}
	p.client = osc508.New(os.Stdout, osc508.Options{
		Name:        "acid",
		TextActions: true,
		OnDemand:    func() { p.jobs <- p.publish },
		OnAction:    func(a osc508.Action) { p.jobs <- func() { p.act(note(a)) } },
	})
	return p
}

func note(a osc508.Action) noted {
	id, _ := strconv.Atoi(a.Key)
	out := noted{"node": id, "do": string(a.Name)}
	switch a.Name {
	case osc508.ActionCustom:
		out["id"] = a.CustomID
	case osc508.ActionSetSelection:
		out["anchor"], out["focus"] = a.Selection.Anchor, a.Selection.Focus
	case osc508.ActionSetValue:
		out["value"] = a.Value
		if a.Num != nil {
			out["num"] = *a.Num
		}
	}
	return out
}

// Sending

func (p *program) tree() osc508.Tree {
	seen := map[int]bool{}
	var place func(id int) *osc508.Element
	place = func(id int) *osc508.Element {
		n := p.nodes[id]
		if n == nil || seen[id] {
			return nil
		}
		seen[id] = true
		var children []*osc508.Element
		for _, c := range n.children() {
			if e := place(c); e != nil {
				children = append(children, e)
			}
		}
		return element(n, children)
	}
	t := osc508.Tree{Root: place(1), Focus: strconv.Itoa(p.focus)}
	node(p.top).into("presentation", &t.Presentation)
	node(p.top).into("region", &t.Region)
	return t
}

func (p *program) publish() {
	if !p.raw && len(p.nodes) > 0 && p.client.Wanted() {
		complain(p.client.Publish(p.tree()))
	}
}

func (p *program) encode(kind string, payload any, full bool, room int) []string {
	if room == 0 {
		room = p.chunk - 80
	}
	p.group++
	return encode(kind, payload, full, room, p.group, p.session)
}

func (p *program) update(full bool, nodes []node, more map[string]any) map[string]any {
	p.seq++
	u := map[string]any{"seq": p.seq, "nodes": nodes}
	if full {
		u["full"], u["root"], u["focus"], u["name"] = true, 1, p.focus, "acid"
		for k, v := range p.top {
			u[k] = v
		}
	}
	for k, v := range more {
		u[k] = v
	}
	return u
}

func (p *program) all() []node {
	out := []node{}
	for _, id := range p.order {
		out = append(out, p.nodes[id])
	}
	return out
}

func (p *program) full() {
	if !p.raw {
		p.publish()
	} else if p.enabled {
		write(p.encode("update", p.update(true, p.all(), nil), true, 0)...)
	}
}

func (p *program) hold(nodes []node, focus int, top map[string]any) {
	p.nodes, p.order = map[int]node{}, nil
	p.put(nodes)
	p.focus, p.top = max(focus, 1), map[string]any{}
	for k, v := range top {
		p.top[k] = v
	}
}

func (p *program) put(nodes []node) {
	for _, n := range nodes {
		if p.nodes[n.id()] == nil {
			p.order = append(p.order, n.id())
		}
		p.nodes[n.id()] = n
	}
}

func (p *program) show(nodes []node, focus int, top map[string]any) {
	p.hold(nodes, focus, top)
	p.draw()
	p.full()
}

func (p *program) patch(nodes []node, o op) {
	p.put(nodes)
	more := map[string]any{}
	for k, v := range o.Top {
		p.top[k], more[k] = v, v
	}
	if o.Focus != 0 {
		p.focus, more["focus"] = o.Focus, o.Focus
	}
	if len(o.Removed) > 0 {
		more["removed"] = o.Removed
	}
	p.prune(o.Removed)
	if o.Draw == nil || *o.Draw {
		p.draw()
	}
	if !p.raw {
		p.publish()
	} else if p.enabled {
		if nodes == nil {
			nodes = []node{}
		}
		write(p.encode("update", p.update(false, nodes, more), false, 0)...)
	}
}

// prune drops the nodes that nothing leads to any more.
func (p *program) prune(removed []int) {
	for _, id := range removed {
		delete(p.nodes, id)
	}
	seen := map[int]bool{}
	var visit func(id int)
	visit = func(id int) {
		if p.nodes[id] == nil || seen[id] {
			return
		}
		seen[id] = true
		for _, c := range p.nodes[id].children() {
			visit(c)
		}
	}
	visit(1)
	p.order = slices.DeleteFunc(p.order, func(id int) bool {
		if !seen[id] {
			delete(p.nodes, id)
		}
		return !seen[id]
	})
}

func (p *program) announce(text string, priority osc508.Priority) {
	if !p.raw {
		complain(p.client.Announce(text, priority))
	} else if p.enabled {
		write(p.encode("announce", map[string]any{"text": text, "priority": priority}, false, 0)...)
	}
}

func (p *program) enable(actions, text bool) {
	p.enabled = true
	if !p.raw {
		p.client.Resume()
		return
	}
	for len(p.started) > 0 {
		<-p.started
	}
	write("\x1b[?2508h")
	// Every sequence has to repeat the key that comes back (§6.2).
	select {
	case c := <-p.started:
		p.chunk, p.session = c.chunk, c.key
	case <-time.After(time.Second):
	}
	if actions {
		write("\x1b[?2509h")
	}
	if text {
		write("\x1b[?2510h")
	}
}

func (p *program) disable() {
	// The library ends its own session and waits for the terminal.
	p.client.Suspend()
	if p.raw && p.enabled {
		write("\x1b[?2508l")
	}
	p.enabled, p.session = false, ""
}

// draw draws the screen, in which every line has a word that no node has, and
// labels have dots between their letters.
func (p *program) draw() {
	if p.inline {
		return
	}
	step := ""
	if p.at >= 0 && p.step >= 0 {
		step = cases[p.at].Steps[p.step].Name
	}
	rows := make([]string, 22)
	rows[0], rows[1] = p.title+"  ("+leak+")", step+"  ("+leak+")"
	for _, id := range p.order {
		n := p.nodes[id]
		var bounds []float64
		if json.Unmarshal(toJSON(n["bounds"]), &bounds) != nil || len(bounds) != 4 || bounds[1] < 3 || bounds[1] >= 21 {
			continue
		}
		var text []string
		for _, f := range []string{"label", "value"} {
			if v, ok := n[f]; ok {
				text = append(text, fmt.Sprint(v))
			}
		}
		letters := []rune(strings.Join(text, " "))
		var drawn []string
		for _, c := range letters[:min(24, len(letters))] {
			if c < ' ' || c > '~' {
				c = '?'
			}
			drawn = append(drawn, string(c))
		}
		rows[int(bounds[1])] = fmt.Sprintf("%v: %s  (%s)", n["role"], strings.Join(drawn, "."), leak)
	}
	out := "\x1b[H"
	for _, r := range rows {
		cut := []rune(r)
		out += string(cut[:min(78, len(cut))]) + "\x1b[K\r\n"
	}
	write(out + "\x1b[J")
}

// Cases

// fresh leaves a clean screen and no session, whatever the last case did.
func (p *program) fresh(raw bool) {
	p.disable()
	write("\x1b[?2026l\x1b[?1049l\x1b[?1049h\x1b[H\x1b[2J")
	p.raw = raw || p.allRaw
	p.hold(nil, 1, nil)
	p.behaviour, p.query, p.current = op{}, "", 0
	p.inline, p.ignoring = false, false
	p.typed, p.actions, p.demands = nil, nil, nil
}

func (p *program) run(at int) {
	c := cases[at]
	p.fresh(c.Raw)
	p.at, p.step, p.title = at, -1, c.ID+": "+c.Title
	if !c.Quiet {
		p.enable(true, true)
	}
	p.next()
}

// next moves to the next step, and reports whether there was one.
func (p *program) next() bool {
	if p.at < 0 || p.step+1 >= len(cases[p.at].Steps) {
		return false
	}
	p.step++
	step := cases[p.at].Steps[p.step]
	for _, o := range step.Ops {
		p.perform(o)
	}
	if step.Draw {
		p.draw()
	}
	return true
}

func (p *program) perform(o op) {
	switch o.Op {
	case "show":
		p.show(o.Nodes, o.Focus, o.Top)
	case "hold":
		p.hold(o.Nodes, o.Focus, o.Top)
	case "patch":
		p.patch(o.Nodes, o)
	case "full":
		p.full()
	case "announce":
		var text string
		complain(json.Unmarshal(o.Text, &text))
		p.announce(text, o.Priority)
	case "write":
		write(strings.ReplaceAll(o.Data, ":k=KEY", p.session))
	case "sleep":
		time.Sleep(time.Duration(o.MS) * time.Millisecond)
	case "disable":
		p.disable()
	case "enable":
		p.enable(o.Actions, string(o.Text) == "true")
	case "inline":
		p.inline = true
	case "behave":
		p.behaviour = o
		if o.Kind == "filter" {
			p.show(p.filter(), 2, nil)
		}
	case "keys":
		if len(p.typed) == 0 {
			for _, k := range o.Keys {
				p.behave(k)
			}
		}
		p.typed = nil
	case "forget":
		p.actions, p.demands = nil, nil
	case "want":
		write("\x1b[?2509h")
	case "pretend":
		p.enabled = o.On
	case "skip":
		p.seq += o.N
	case "ignore":
		p.ignoring = o.On
	case "message":
		sent := p.encode("update", p.update(o.Full, o.Nodes, nil), o.Full, o.Room)
		if o.SameSeq {
			p.seq--
		}
		for _, part := range sent[:len(sent)-o.Drop] {
			write(part, o.Between)
		}
	default:
		panic("no operation " + o.Op)
	}
}

// What the cases that take input do with it

func (p *program) behave(k keyPress) {
	by := map[keyPress]int{"\x1b[A": -1, "\x1b[B": 1}[k]
	r, size := utf8.DecodeRuneInString(string(k))
	typed := size == len(k) && unicode.IsPrint(r)
	switch p.behaviour.Kind {
	case "list":
		if by == 0 {
			return
		}
		items := p.behaviour.Items
		to := items[min(max(slices.Index(items, p.focus)+by, 0), len(items)-1)]
		var nodes []node
		for _, i := range items {
			nodes = append(nodes, p.nodes[i].with(node{"selected": i == to}))
		}
		p.patch(nodes, op{Focus: to})
	case "text":
		n := p.nodes[p.behaviour.ID]
		text := []rune(n["value"].(string))
		var sel osc508.Selection
		n.into("sel", &sel)
		at := sel.Focus
		switch {
		case k == "\x7f" && at > 0:
			at--
			text = slices.Delete(text, at, at+1)
		case k == "\x1b[D":
			at = max(at-1, 0)
		case k == "\x1b[C":
			at = min(at+1, len(text))
		case typed:
			text = slices.Insert(text, at, r)
			at++
		}
		p.patch([]node{n.with(node{"value": string(text), "sel": osc508.Selection{Anchor: at, Focus: at}})}, op{})
	case "filter":
		switch {
		case k == "\x7f":
			_, size := utf8.DecodeLastRuneInString(p.query)
			p.query = p.query[:len(p.query)-size]
		case by != 0:
			p.current = max(p.current+by, 0)
		case typed:
			p.query, p.current = p.query+string(k), 0
		}
		p.patch(p.filter(), op{})
	}
}

func (p *program) filter() []node {
	var items []node
	children := []any{}
	for i, name := range p.behaviour.Names {
		if strings.Contains(name, p.query) {
			at := len(items)
			items = append(items, node{"id": 10 + i, "role": "option", "label": name, "pos": at + 1, "actions": []string{"click"}, "bounds": []int{0, 6 + at, 60, 1}})
			children = append(children, 10+i)
		}
	}
	p.current = min(p.current, max(len(items)-1, 0))
	for i, n := range items {
		n["size"], n["selected"] = len(items), i == p.current
	}
	end := utf8.RuneCountInString(p.query)
	field := node{"id": 2, "role": "combobox", "label": "Search", "value": p.query, "sel": osc508.Selection{Anchor: end, Focus: end}, "controls": []int{4},
		"expanded": len(items) > 0, "actions": []string{"set_value", "set_selection"}, "bounds": []int{0, 4, 60, 1}}
	list := node{"id": 4, "role": "listbox", "label": "Results", "bounds": []int{0, 6, 60, 5}}
	if len(items) > 0 {
		field["active"], list["children"] = items[p.current].id(), children
	}
	return append([]node{
		{"id": 1, "role": "group", "label": "Finder", "children": []any{2, 3, 4}}, field,
		{"id": 3, "role": "status", "label": fmt.Sprintf("%d results", len(items)), "bounds": []int{0, 5, 60, 1}}, list,
	}, items...)
}

func (p *program) act(a noted) {
	p.actions = append(p.actions, a)
	id, do := whole(a["node"]), a["do"].(string)
	if p.at < 0 {
		if do == "click" || do == "focus" {
			p.choose(id-10, do == "click")
		}
		return
	}
	n := p.nodes[id]
	if n == nil {
		return
	}
	switch kind := p.behaviour.Kind; {
	case kind == "slider" && (do == "increment" || do == "decrement"):
		by := 1
		if do == "decrement" {
			by = -1
		}
		num := min(max(whole(n["num"])+by, 0), len(p.behaviour.Values)-1)
		p.patch([]node{n.with(node{"num": num, "value": p.behaviour.Values[num]})}, op{})
	case kind == "toggle" && (do == "expand" || do == "collapse"):
		p.patch([]node{n.with(node{"expanded": do == "expand"})}, op{})
	case kind == "filter" && do == "set_value":
		p.query, _ = a["value"].(string)
		p.current = 0
		p.patch(p.filter(), op{})
	}
}

// The list of cases

func (p *program) index() {
	p.fresh(false)
	p.at, p.step, p.title = -1, -1, "OSC 508 acid test"
	p.enable(true, true)
	p.showIndex()
}

func (p *program) choose(at int, open bool) {
	p.picked = min(max(at, 0), len(cases)-1)
	if open {
		p.run(p.picked)
	} else {
		p.showIndex()
	}
}

func (p *program) showIndex() {
	first := max(min(p.picked-8, len(cases)-16), 0)
	children := []any{}
	var items []node
	for i := first; i < min(first+16, len(cases)); i++ {
		children = append(children, 10+i)
		items = append(items, node{"id": 10 + i, "role": "option", "label": cases[i].Title, "description": cases[i].ID, "pos": i + 1, "size": len(cases),
			"selected": i == p.picked, "actions": []string{"click", "focus"}, "bounds": []int{0, 4 + i - first, 78, 1}})
	}
	p.show(append([]node{
		{"id": 1, "role": "group", "label": p.title, "children": []any{2}},
		{"id": 2, "role": "listbox", "label": "Cases", "children": children, "bounds": []int{0, 4, 78, 16}},
	}, items...), 10+p.picked, nil)
}

// Input

// read passes on what the terminal sends. The client gets it here rather than
// as a job, because ending a session waits for the terminal's answer.
func (p *program) read() {
	buf := make([]byte, 65536)
	pending := ""
	for {
		n, err := os.Stdin.Read(buf)
		if err != nil {
			p.jobs <- func() { p.stop = true }
			return
		}
		p.client.Feed(buf[:n])
		var messages []any
		messages, pending = parse(pending + string(buf[:n]))
		for _, m := range messages {
			// Not a job, because the one that starts a session waits for it.
			if c, ok := m.(capabilities); ok {
				select {
				case p.started <- c:
				default:
				}
				continue
			}
			p.jobs <- func() { p.receive(m) }
		}
	}
}

func (p *program) receive(message any) {
	switch m := message.(type) {
	case keyPress:
		p.key(m)
	case demand:
		p.demands = append(p.demands, m)
		if p.raw && !p.ignoring && len(p.nodes) > 0 {
			p.full()
		}
	case noted:
		if p.raw {
			p.act(m)
		}
	}
}

func (p *program) key(k keyPress) {
	command := commands[k]
	switch {
	case command == "quit":
		p.stop = true
	case command == "list":
		p.index()
	case p.at < 0:
		switch {
		case k == "\x1b[A" || k == "k":
			p.choose(p.picked-1, false)
		case k == "\x1b[B" || k == "j":
			p.choose(p.picked+1, false)
		case k == "\r" || command == "next":
			p.choose(p.picked, true)
		}
	case command == "next":
		if p.next() {
			return
		}
		if p.at+1 < len(cases) {
			p.run(p.at + 1)
		} else {
			p.index()
		}
	case command == "previous":
		p.run(max(p.at-1, 0))
	case command == "again":
		p.run(p.at)
	case command == "expected":
		step := cases[p.at].Steps[p.step]
		p.announce(step.Name+". "+step.Summary, osc508.PriorityAssertive)
	default:
		p.typed = append(p.typed, k)
		p.behave(k)
	}
}

// What runner/run.py asks for

func (p *program) listen(conn net.Conn) {
	lines := bufio.NewScanner(conn)
	for lines.Scan() {
		var q struct{ Cmd, Case string }
		complain(json.Unmarshal(lines.Bytes(), &q))
		p.jobs <- func() { _, _ = conn.Write(append(toJSON(p.answer(q.Cmd, q.Case)), '\n')) }
	}
	p.jobs <- func() { p.stop = true }
}

func (p *program) answer(cmd, id string) map[string]any {
	switch cmd {
	case "go":
		p.run(find(id))
	case "next":
		return map[string]any{"done": !p.next()}
	case "quit":
		p.stop = true
	case "state":
		return map[string]any{"nodes": p.all(), "focus": p.focus, "top": p.top, "enabled": p.enabled, "raw": p.raw,
			"typed": append([]keyPress{}, p.typed...), "actions": append([]noted{}, p.actions...), "demands": append([]demand{}, p.demands...)}
	}
	return map[string]any{"done": false}
}

func find(id string) int {
	return slices.IndexFunc(cases, func(c testCase) bool { return c.ID == id })
}

// supported waits for the terminal's answer.
func (p *program) supported() bool {
	p.client.Start()
	for range 300 {
		if yes, answered := p.client.Supported(); answered {
			return yes
		}
		time.Sleep(10 * time.Millisecond)
	}
	return false
}

func main() {
	start := flag.String("case", "", "start at this case")
	list := flag.Bool("list", false, "print the cases")
	raw := flag.Bool("raw", false, "send every case without the library")
	control := flag.String("control", "", "a socket to take orders from, for runner/run.py")
	flag.Parse()
	if err := json.Unmarshal(casesJSON, &cases); err != nil {
		panic(err)
	}
	if *list {
		for _, c := range cases {
			fmt.Printf("%-22s §%-8s %s\n%22s %s\n", c.ID, c.Section, c.Title, "", c.Why)
		}
		return
	}
	if *start != "" && find(*start) < 0 {
		fmt.Fprintf(os.Stderr, "No case %s, see --list\n", *start)
		os.Exit(2)
	}
	if err := session(*start, *control, *raw); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}

func session(start, control string, raw bool) error {
	saved, err := term.MakeRaw(int(os.Stdin.Fd()))
	if err != nil {
		return err
	}
	plain, err := interpretEscapes()
	if err != nil {
		return err
	}
	defer plain()
	defer func() {
		write("\x1b[?7h\x1b[?1049l")
		_ = term.Restore(int(os.Stdin.Fd()), saved)
	}()
	write("\x1b[?1049h\x1b[?7l")
	p := newProgram(raw)
	go p.read()
	defer p.client.Close()
	defer p.disable()

	supported := p.supported()
	if control != "" {
		network := "unix"
		if address, isTCP := strings.CutPrefix(control, "tcp:"); isTCP { // Python has no Unix sockets on Windows
			network, control = "tcp", address
		}
		conn, err := net.Dial(network, control)
		if err != nil {
			return err
		}
		if _, err := conn.Write(append(toJSON(map[string]any{"supported": supported}), '\n')); err != nil {
			return err
		}
		go p.listen(conn)
	} else if !supported {
		return fmt.Errorf("this terminal doesn't support OSC 508")
	} else if start != "" {
		p.run(find(start))
	} else {
		p.index()
	}
	ended := make(chan os.Signal, 1)
	signal.Notify(ended, syscall.SIGTERM, syscall.SIGHUP)
	for !p.stop {
		select {
		case job := <-p.jobs:
			job()
		case <-ended:
			p.stop = true
		}
	}
	return nil
}
