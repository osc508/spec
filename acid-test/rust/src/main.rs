//! The acid test, on the Rust library. The README says what it's for and which
//! keys it takes, and cases/record.py what each operation does.

mod element;
mod raw;

use element::{element, noted, presentation, region};
use osc508::{Client, Element, Priority, Role, Tree};
use raw::Message;
use rustix::{
    event::{PollFd, PollFlags, Timespec, poll},
    termios::{OptionalActions, tcgetattr, tcsetattr},
};
use serde_json::{Map, Value, json};
use std::{
    collections::HashSet,
    env,
    error::Error,
    io::{BufRead as _, BufReader, Write as _, stdin, stdout},
    os::unix::net::UnixStream,
    process::ExitCode,
    thread::sleep,
    time::{Duration, Instant},
};

const LEAK: &str = "wallpaper";

fn write(data: &str) {
    let mut out = stdout().lock();
    // A terminal that has gone ends the input too.
    let _ = out.write_all(data.as_bytes()).and_then(|()| out.flush());
}

fn number(value: &Value) -> usize {
    value.as_u64().and_then(|n| usize::try_from(n).ok()).unwrap_or(0)
}

fn list(value: &Value) -> &[Value] {
    value.as_array().map_or(&[], Vec::as_slice)
}

fn text(value: &Value) -> &str {
    value.as_str().unwrap_or_default()
}

/// A node with some fields changed.
fn with(node: &Value, fields: &Value) -> Value {
    let mut node = node.clone();
    for (field, value) in fields.as_object().into_iter().flatten() {
        node[field] = value.clone();
    }
    node
}

#[allow(clippy::struct_excessive_bools)]
struct Program {
    cases: Vec<Value>,
    client: Client,
    /// Send every case without the library.
    all_raw: bool,
    /// Whether this case is.
    raw: bool,
    /// Whether the terminal should have the tree.
    enabled: bool,

    /// The case, or `None` in the list of them.
    at: Option<usize>,
    /// How many of its steps have been taken.
    steps: usize,
    title: String,
    inline: bool,
    picked: usize,

    nodes: Vec<Value>,
    focus: usize,
    top: Map<String, Value>,
    behaviour: Value,
    query: String,
    current: usize,

    typed: Vec<String>,
    actions: Vec<Value>,
    demands: Vec<Value>,

    input: Vec<u8>,
    /// Input that came while waiting for a key.
    later: Vec<u8>,
    chunk: usize,
    /// The session's key, for raw cases.
    key: String,
    seq: u64,
    group: u64,
    ignoring: bool,
    stop: bool,
}

impl Program {
    fn new(cases: Vec<Value>, all_raw: bool) -> Self {
        Self {
            cases,
            client: Client::start("acid"),
            all_raw,
            raw: false,
            enabled: false,
            at: None,
            steps: 0,
            title: String::new(),
            inline: false,
            picked: 0,
            nodes: Vec::new(),
            focus: 1,
            top: Map::new(),
            behaviour: Value::Null,
            query: String::new(),
            current: 0,
            typed: Vec::new(),
            actions: Vec::new(),
            demands: Vec::new(),
            input: Vec::new(),
            later: Vec::new(),
            chunk: 4096,
            key: String::new(),
            seq: 0,
            group: 0,
            ignoring: false,
            stop: false,
        }
    }

    // Sending

    fn node(&self, id: usize) -> Option<&Value> {
        self.nodes.iter().find(|node| number(&node["id"]) == id)
    }

    fn tree(&self) -> Tree {
        fn place(
            nodes: &std::collections::HashMap<usize, &Value>,
            seen: &mut HashSet<usize>,
            id: usize,
        ) -> Option<Element> {
            let node = nodes.get(&id).filter(|_| seen.insert(id))?;
            let children = list(&node["children"]).iter().filter_map(|child| place(nodes, seen, number(child)));
            Some(element(node, children.collect()))
        }
        let nodes = self.nodes.iter().map(|node| (number(&node["id"]), node)).collect();
        let top = Value::Object(self.top.clone());
        Tree {
            root: place(&nodes, &mut HashSet::new(), 1).unwrap_or_else(|| Element::new(Role::Generic, "1")),
            focus: self.focus.to_string(),
            region: region(&top["region"]),
            presentation: presentation(&top["presentation"]),
        }
    }

    fn publish(&self) {
        if !self.raw
            && !self.nodes.is_empty()
            && self.client.wanted()
            && let Err(error) = self.client.publish(&self.tree())
        {
            eprintln!("{error}");
        }
    }

    fn encode(&mut self, kind: &str, payload: &Value, full: bool, room: Option<usize>) -> Vec<String> {
        self.group += 1;
        raw::encode(kind, payload, full, room.unwrap_or(self.chunk - 80), self.group, &self.key)
    }

    fn update(&mut self, full: bool, nodes: &[Value], more: Map<String, Value>) -> Value {
        self.seq += 1;
        let mut update = json!({ "seq": self.seq });
        if full {
            update = json!({ "seq": self.seq, "full": true, "root": 1, "focus": self.focus, "name": "acid" });
            update = with(&update, &Value::Object(self.top.clone()));
        }
        update = with(&update, &Value::Object(more));
        update["nodes"] = json!(nodes);
        update
    }

    fn full(&mut self) {
        if !self.raw {
            self.publish();
        } else if self.enabled {
            let update = self.update(true, &self.nodes.clone(), Map::new());
            write(&self.encode("update", &update, true, None).concat());
        }
    }

    fn hold(&mut self, nodes: Vec<Value>, focus: usize, top: &Value) {
        self.nodes = nodes;
        self.focus = focus.max(1);
        self.top = top.as_object().cloned().unwrap_or_default();
    }

    fn show(&mut self, nodes: Vec<Value>, focus: usize, top: &Value) {
        self.hold(nodes, focus, top);
        self.draw();
        self.full();
    }

    /// Changes some nodes. `op` can have a focus, a top and nodes to remove.
    fn patch(&mut self, nodes: &[Value], op: &Value) {
        for node in nodes {
            match self.nodes.iter_mut().find(|old| old["id"] == node["id"]) {
                Some(old) => *old = node.clone(),
                None => self.nodes.push(node.clone()),
            }
        }
        let mut more = op["top"].as_object().cloned().unwrap_or_default();
        self.top.extend(more.clone());
        if let Some(focus) = op.get("focus") {
            self.focus = number(focus);
            more.insert("focus".into(), focus.clone());
        }
        if let Some(removed) = op.get("removed") {
            self.nodes.retain(|node| !list(removed).contains(&node["id"]));
            more.insert("removed".into(), removed.clone());
        }
        self.prune();
        if op["draw"] != json!(false) {
            self.draw();
        }
        if !self.raw {
            self.publish();
        } else if self.enabled {
            let update = self.update(false, nodes, more);
            write(&self.encode("update", &update, false, None).concat());
        }
    }

    /// Drops the nodes that nothing leads to any more.
    fn prune(&mut self) {
        let mut seen = HashSet::new();
        let mut todo = vec![1];
        let children: std::collections::HashMap<usize, Vec<usize>> = self
            .nodes
            .iter()
            .map(|node| (number(&node["id"]), list(&node["children"]).iter().map(number).collect()))
            .collect();
        while let Some(id) = todo.pop() {
            if let Some(children) = children.get(&id).filter(|_| seen.insert(id)) {
                todo.extend(children);
            }
        }
        self.nodes.retain(|node| seen.contains(&number(&node["id"])));
    }

    fn announce(&mut self, text: &str, priority: &str) {
        if !self.raw {
            let priority = if priority == "assertive" { Priority::Assertive } else { Priority::Polite };
            let _ = self.client.announce(text, priority);
        } else if self.enabled {
            let payload = json!({ "text": text, "priority": priority });
            write(&self.encode("announce", &payload, false, None).concat());
        }
    }

    fn enable(&mut self, actions: bool, text: bool) {
        self.enabled = true;
        if !self.raw {
            self.client.resume();
            return;
        }
        write("\x1b[?2508h");
        self.wait_for_key();
        if actions {
            write("\x1b[?2509h");
        }
        if text {
            write("\x1b[?2510h");
        }
    }

    fn disable(&mut self) {
        // The library ends its own session and reads the terminal's answer.
        self.client.suspend();
        if self.raw && self.enabled {
            write("\x1b[?2508l");
        }
        self.enabled = false;
        self.key.clear();
    }

    /// Every sequence has to repeat the key that comes back (§6.2). Whatever
    /// else comes is for later, so that nothing changes in the middle of a
    /// step.
    fn wait_for_key(&mut self) {
        let end = Instant::now() + Duration::from_secs(1);
        // What's there already can have the last session's key.
        let old = self.later.len();
        while Instant::now() < end {
            let input = stdin();
            let timeout = Timespec::try_from(Duration::from_millis(50)).ok();
            let mut ready = [PollFd::new(&input, PollFlags::IN)];
            if !matches!(poll(&mut ready, timeout.as_ref()), Ok(1..)) {
                continue;
            }
            let mut buffer = [0; 4096];
            let Ok(size @ 1..) = rustix::io::read(&input, &mut buffer) else { return };
            self.later.extend_from_slice(&buffer[..size]);
            let found = raw::parse(&mut self.later[old..].to_vec()).into_iter().find_map(|message| match message {
                Message::Capabilities(size, key) => Some((size, key)),
                _ => None,
            });
            if let Some((size, key)) = found {
                (self.chunk, self.key) = (size.max(4096), key);
                return;
            }
        }
    }

    /// Draws the screen, in which every line has a word that no node has, and
    /// labels have dots between their letters.
    fn draw(&self) {
        if self.inline {
            return;
        }
        let step = self.at.map_or("", |at| text(&self.cases[at]["steps"][self.steps.saturating_sub(1)]["name"]));
        let mut rows = vec![String::new(); 22];
        rows[0] = format!("{}  ({LEAK})", self.title);
        rows[1] = format!("{step}  ({LEAK})");
        for node in &self.nodes {
            let bounds = list(&node["bounds"]);
            let row = bounds.get(1).map_or(0, number);
            if bounds.len() != 4 || !(3..21).contains(&row) {
                continue;
            }
            let words: Vec<&str> = ["label", "value"].iter().filter_map(|field| node[field].as_str()).collect();
            let drawn: Vec<String> = words
                .join(" ")
                .chars()
                .take(24)
                .map(|c| if (' '..='~').contains(&c) { c.into() } else { "?".into() })
                .collect();
            rows[row] = format!("{}: {}  ({LEAK})", text(&node["role"]), drawn.join("."));
        }
        let rows: Vec<String> =
            rows.iter().map(|row| row.chars().take(78).collect::<String>() + "\x1b[K\r\n").collect();
        write(&format!("\x1b[H{}\x1b[J", rows.concat()));
    }

    // Cases

    /// A clean screen and no session, whatever the last case did.
    fn fresh(&mut self, raw: bool) {
        self.disable();
        write("\x1b[?2026l\x1b[?1049l\x1b[?1049h\x1b[H\x1b[2J");
        self.raw = raw || self.all_raw;
        self.hold(Vec::new(), 1, &Value::Null);
        self.behaviour = Value::Null;
        self.query.clear();
        self.current = 0;
        self.inline = false;
        self.ignoring = false;
        self.typed.clear();
        self.actions.clear();
        self.demands.clear();
    }

    fn go(&mut self, at: usize) {
        let case = &self.cases[at];
        let quiet = case["quiet"] == json!(true);
        let title = format!("{}: {}", text(&case["id"]), text(&case["title"]));
        self.fresh(case["raw"] == json!(true));
        self.at = Some(at);
        self.steps = 0;
        self.title = title;
        if !quiet {
            self.enable(true, true);
        }
        self.next();
    }

    /// Moves to the next step. False when the case has no more.
    fn next(&mut self) -> bool {
        let Some(step) = self.at.and_then(|at| self.cases[at]["steps"].get(self.steps)).cloned() else {
            return false;
        };
        self.steps += 1;
        for op in list(&step["ops"]) {
            self.perform(op);
        }
        if step["draw"] == json!(true) {
            self.draw();
        }
        true
    }

    fn perform(&mut self, op: &Value) {
        let nodes = || list(&op["nodes"]).to_vec();
        let on = op["on"] == json!(true);
        match text(&op["op"]) {
            "show" => self.show(nodes(), number(&op["focus"]), &op["top"]),
            "hold" => self.hold(nodes(), number(&op["focus"]), &op["top"]),
            "patch" => self.patch(&nodes(), op),
            "full" => self.full(),
            "announce" => self.announce(text(&op["text"]), text(&op["priority"])),
            "write" => write(&text(&op["data"]).replace(":k=KEY", &self.key)),
            "sleep" => sleep(Duration::from_millis(op["ms"].as_u64().unwrap_or(0))),
            "disable" => self.disable(),
            "enable" => self.enable(op["actions"] == json!(true), op["text"] == json!(true)),
            "inline" => self.inline = true,
            "behave" => {
                self.behaviour = op.clone();
                if op["kind"] == "filter" {
                    let nodes = self.filter();
                    self.show(nodes, 2, &Value::Null);
                }
            }
            "keys" => {
                if self.typed.is_empty() {
                    for key in list(&op["keys"]) {
                        self.behave(text(key));
                    }
                }
                self.typed.clear();
            }
            "forget" => {
                self.actions.clear();
                self.demands.clear();
            }
            "want" => write("\x1b[?2509h"),
            "pretend" => self.enabled = on,
            "skip" => self.seq += op["n"].as_u64().unwrap_or(0),
            "ignore" => self.ignoring = on,
            "message" => {
                let full = op["full"] == json!(true);
                let update = self.update(full, &nodes(), Map::new());
                let sent = self.encode("update", &update, full, op.get("room").map(number));
                if op["same_seq"] == json!(true) {
                    self.seq -= 1;
                }
                for part in &sent[..sent.len() - number(&op["drop"])] {
                    write(&format!("{part}{}", text(&op["between"])));
                }
            }
            other => panic!("no operation {other}"),
        }
    }

    // What the cases that take input do with it

    fn behave(&mut self, key: &str) {
        let (up, down) = (key == "\x1b[A", key == "\x1b[B");
        let typed = key.chars().next().filter(|c| c.len_utf8() == key.len() && !c.is_control());
        let behaviour = self.behaviour.clone();
        match text(&behaviour["kind"]) {
            "list" if up || down => {
                let items: Vec<usize> = list(&behaviour["items"]).iter().map(number).collect();
                let at = items.iter().position(|&id| id == self.focus).unwrap_or(0);
                let to = items[if up { at.saturating_sub(1) } else { (at + 1).min(items.len() - 1) }];
                let nodes: Vec<Value> = items
                    .iter()
                    .filter_map(|&id| Some(with(self.node(id)?, &json!({ "selected": id == to }))))
                    .collect();
                self.patch(&nodes, &json!({ "focus": to }));
            }
            "text" => {
                let Some(node) = self.node(number(&behaviour["id"])) else { return };
                let mut value: Vec<char> = text(&node["value"]).chars().collect();
                let mut at = number(&node["sel"]["focus"]);
                match (key, typed) {
                    ("\x7f", _) if at > 0 => {
                        at -= 1;
                        value.remove(at);
                    }
                    ("\x1b[D", _) => at = at.saturating_sub(1),
                    ("\x1b[C", _) => at = (at + 1).min(value.len()),
                    (_, Some(c)) => {
                        value.insert(at, c);
                        at += 1;
                    }
                    _ => {}
                }
                let value: String = value.into_iter().collect();
                let node = with(node, &json!({ "value": value, "sel": { "anchor": at, "focus": at } }));
                self.patch(&[node], &Value::Null);
            }
            "filter" => {
                match (key, typed) {
                    ("\x7f", _) => _ = self.query.pop(),
                    _ if up => self.current = self.current.saturating_sub(1),
                    _ if down => self.current += 1,
                    (_, Some(c)) => {
                        self.query.push(c);
                        self.current = 0;
                    }
                    _ => {}
                }
                let nodes = self.filter();
                self.patch(&nodes, &Value::Null);
            }
            _ => {}
        }
    }

    fn filter(&mut self) -> Vec<Value> {
        let names = list(&self.behaviour["names"]).iter().map(text).enumerate();
        let shown: Vec<(usize, &str)> = names.filter(|(_, name)| name.contains(&self.query)).collect();
        self.current = self.current.min(shown.len().saturating_sub(1));
        let ids: Vec<usize> = shown.iter().map(|(i, _)| 10 + i).collect();
        let end = self.query.chars().count();
        let mut field = json!({
            "id": 2, "role": "combobox", "label": "Search", "value": self.query, "sel": { "anchor": end, "focus": end },
            "controls": [4], "expanded": !ids.is_empty(), "actions": ["set_value", "set_selection"], "bounds": [0, 4, 60, 1],
        });
        let mut results = json!({ "id": 4, "role": "listbox", "label": "Results", "bounds": [0, 6, 60, 5] });
        if let Some(id) = ids.get(self.current) {
            field["active"] = json!(id);
            results["children"] = json!(ids);
        }
        let mut nodes = vec![
            json!({ "id": 1, "role": "group", "label": "Finder", "children": [2, 3, 4] }),
            field,
            json!({ "id": 3, "role": "status", "label": format!("{} results", ids.len()), "bounds": [0, 5, 60, 1] }),
            results,
        ];
        nodes.extend(shown.iter().enumerate().map(|(at, (i, name))| {
            json!({
                "id": 10 + i, "role": "option", "label": name, "pos": at + 1, "size": ids.len(),
                "selected": at == self.current, "actions": ["click"], "bounds": [0, 6 + at, 60, 1],
            })
        }));
        nodes
    }

    fn act(&mut self, action: Value) {
        let id = number(&action["node"]);
        let name = text(&action["do"]).to_owned();
        let value = text(&action["value"]).to_owned();
        self.actions.push(action);
        if self.at.is_none() {
            if name == "click" || name == "focus" {
                self.choose(id.saturating_sub(10), name == "click");
            }
            return;
        }
        let Some(node) = self.node(id) else { return };
        match (text(&self.behaviour["kind"]), name.as_str()) {
            ("slider", "increment" | "decrement") => {
                let values = list(&self.behaviour["values"]);
                let old = number(&node["num"]);
                let num = if name == "increment" { (old + 1).min(values.len() - 1) } else { old.saturating_sub(1) };
                let node = with(node, &json!({ "num": num, "value": values[num] }));
                self.patch(&[node], &Value::Null);
            }
            ("toggle", "expand" | "collapse") => {
                let node = with(node, &json!({ "expanded": name == "expand" }));
                self.patch(&[node], &Value::Null);
            }
            ("filter", "set_value") => {
                self.query = value;
                self.current = 0;
                let nodes = self.filter();
                self.patch(&nodes, &Value::Null);
            }
            _ => {}
        }
    }

    // The list of cases

    fn index(&mut self) {
        self.fresh(false);
        self.at = None;
        self.title = "OSC 508 acid test".into();
        self.enable(true, true);
        self.show_index();
    }

    fn choose(&mut self, at: usize, open: bool) {
        self.picked = at.min(self.cases.len() - 1);
        if open {
            self.go(self.picked);
        } else {
            self.show_index();
        }
    }

    fn show_index(&mut self) {
        let size = self.cases.len();
        let first = self.picked.saturating_sub(8).min(size.saturating_sub(16));
        let shown = first..size.min(first + 16);
        let ids: Vec<usize> = shown.clone().map(|i| 10 + i).collect();
        let mut nodes = vec![
            json!({ "id": 1, "role": "group", "label": self.title, "children": [2] }),
            json!({ "id": 2, "role": "listbox", "label": "Cases", "children": ids, "bounds": [0, 4, 78, 16] }),
        ];
        nodes.extend(shown.map(|i| {
            json!({
                "id": 10 + i, "role": "option", "label": self.cases[i]["title"], "description": self.cases[i]["id"],
                "pos": i + 1, "size": size, "selected": i == self.picked, "actions": ["click", "focus"],
                "bounds": [0, 4 + i - first, 78, 1],
            })
        }));
        self.show(nodes, 10 + self.picked, &Value::Null);
    }

    // Input

    fn feed(&mut self, data: &[u8]) {
        self.client.feed(data);
        self.input.extend_from_slice(data);
        let messages = raw::parse(&mut self.input);
        let demanded = messages.iter().any(|message| matches!(message, Message::Demand(_)));
        if demanded {
            self.publish();
        }
        for action in self.client.drain_actions() {
            self.act(noted(&action));
        }
        for message in messages {
            match message {
                Message::Key(key) => self.key(&key),
                // The key was read when the session started.
                Message::Capabilities(size, _) => self.chunk = size.max(4096),
                Message::Demand(reason) => {
                    self.demands.push(json!({ "reason": reason }));
                    if self.raw && !self.ignoring && !self.nodes.is_empty() {
                        self.full();
                    }
                }
                Message::Action(action) if self.raw => self.act(action),
                Message::Action(_) => {}
            }
        }
    }

    fn key(&mut self, key: &str) {
        match (raw::command(key), self.at) {
            ("quit", _) => self.stop = true,
            ("list", _) => self.index(),
            (command, None) => match key {
                "\x1b[A" | "k" => self.choose(self.picked.saturating_sub(1), false),
                "\x1b[B" | "j" => self.choose(self.picked + 1, false),
                _ if key == "\r" || command == "next" => self.choose(self.picked, true),
                _ => {}
            },
            ("next", Some(at)) => {
                if self.next() {
                } else if at + 1 < self.cases.len() {
                    self.go(at + 1);
                } else {
                    self.index();
                }
            }
            ("previous", Some(at)) => self.go(at.saturating_sub(1)),
            ("again", Some(at)) => self.go(at),
            ("expected", Some(at)) => {
                let step = &self.cases[at]["steps"][self.steps - 1];
                let expected = format!("{}. {}", text(&step["name"]), text(&step["summary"]));
                self.announce(&expected, "assertive");
            }
            _ => {
                self.typed.push(key.into());
                self.behave(key);
            }
        }
    }

    // What runner/run.py asks for

    fn answer(&mut self, question: &Value) -> Value {
        match text(&question["cmd"]) {
            "go" => {
                if let Some(at) = self.find(text(&question["case"])) {
                    self.go(at);
                }
            }
            "next" => return json!({ "done": !self.next() }),
            "quit" => self.stop = true,
            "state" => {
                return json!({
                    "nodes": self.nodes, "focus": self.focus, "top": self.top, "enabled": self.enabled, "raw": self.raw,
                    "typed": self.typed, "actions": self.actions, "demands": self.demands,
                });
            }
            _ => {}
        }
        json!({ "done": false })
    }

    fn find(&self, id: &str) -> Option<usize> {
        self.cases.iter().position(|case| case["id"] == id)
    }

    /// Reads what there is, waiting up to `timeout` for it. Returns whether the
    /// control socket has something too.
    fn read(&mut self, control: Option<&UnixStream>, timeout: Duration) -> std::io::Result<bool> {
        if !self.later.is_empty() {
            let later = std::mem::take(&mut self.later);
            self.feed(&later);
        }
        let input = stdin();
        let mut ready = vec![PollFd::new(&input, PollFlags::IN)];
        ready.extend(control.map(|socket| PollFd::new(socket, PollFlags::IN)));
        let timeout = Timespec::try_from(timeout).ok();
        match poll(&mut ready, timeout.as_ref()) {
            Err(rustix::io::Errno::INTR) => return Ok(false),
            other => other?,
        };
        let asked = ready.get(1).is_some_and(|fd| !fd.revents().is_empty());
        if !ready[0].revents().is_empty() {
            let mut buffer = [0; 65536];
            // Not through stdin's own buffer, which poll can't see into.
            let size = rustix::io::read(&input, &mut buffer)?;
            self.stop |= size == 0;
            self.feed(&buffer[..size]);
        }
        Ok(asked)
    }

    fn supported(&mut self) -> std::io::Result<bool> {
        let end = Instant::now() + Duration::from_secs(3);
        while self.client.supported().is_none() && Instant::now() < end {
            self.read(None, Duration::from_millis(50))?;
        }
        Ok(self.client.supported() == Some(true))
    }

    fn run(&mut self, start: Option<&str>, control: Option<&str>) -> Result<(), Box<dyn Error>> {
        let supported = self.supported()?;
        let socket = control.map(UnixStream::connect).transpose()?;
        let mut lines = socket.as_ref().map(UnixStream::try_clone).transpose()?.map(BufReader::new);
        if let Some(mut socket) = socket.as_ref() {
            writeln!(socket, "{}", json!({ "supported": supported }))?;
        } else if !supported {
            return Err("this terminal doesn't support OSC 508".into());
        } else if let Some(at) = start.and_then(|id| self.find(id)) {
            self.go(at);
        } else {
            self.index();
        }
        while !self.stop {
            let asked = self.read(socket.as_ref(), Duration::from_secs(1))?;
            if let (true, Some(lines), Some(mut socket)) = (asked, lines.as_mut(), socket.as_ref()) {
                // One question at a time, each answered before the next.
                let mut line = String::new();
                if lines.read_line(&mut line)? == 0 {
                    break;
                }
                let answer = self.answer(&serde_json::from_str(&line)?);
                writeln!(socket, "{answer}")?;
            }
        }
        Ok(())
    }
}

fn main() -> ExitCode {
    let cases: Vec<Value> = serde_json::from_str(include_str!("../../cases/cases.json")).expect("cases.json is valid");
    let mut arguments = env::args().skip(1);
    let (mut raw, mut start, mut control) = (false, None, None);
    while let Some(argument) = arguments.next() {
        match argument.as_str() {
            "--list" => {
                for case in &cases {
                    let [id, section, title, why] = ["id", "section", "title", "why"].map(|field| text(&case[field]));
                    println!("{id:22} §{section:8} {title}\n{:22} {why}", "");
                }
                return ExitCode::SUCCESS;
            }
            "--raw" => raw = true,
            "--case" => start = arguments.next(),
            "--control" => control = arguments.next(),
            _ => {
                eprintln!("osc508-acid-test [--case ID] [--raw] [--list]");
                return ExitCode::from(2);
            }
        }
    }
    if start.as_ref().is_some_and(|id| !cases.iter().any(|case| case["id"] == *id)) {
        eprintln!("No such case, see --list");
        return ExitCode::from(2);
    }
    let result = session(cases, raw, start.as_deref(), control.as_deref());
    if let Err(error) = &result {
        eprintln!("{error}");
    }
    if result.is_ok() { ExitCode::SUCCESS } else { ExitCode::FAILURE }
}

fn session(cases: Vec<Value>, raw: bool, start: Option<&str>, control: Option<&str>) -> Result<(), Box<dyn Error>> {
    let input = stdin();
    let saved = tcgetattr(&input)?;
    let mut mode = saved.clone();
    mode.make_raw();
    tcsetattr(&input, OptionalActions::Now, &mode)?;
    write("\x1b[?1049h\x1b[?7l");
    let mut program = Program::new(cases, raw);
    let result = program.run(start, control);
    program.disable();
    drop(program);
    write("\x1b[?7h\x1b[?1049l");
    tcsetattr(&input, OptionalActions::Now, &saved)?;
    result
}
