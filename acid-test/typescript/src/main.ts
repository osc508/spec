// The acid test, on the TypeScript library. The README says what it's for and
// which keys it takes, and cases/record.py what each operation does.
import { readFileSync } from "node:fs"
import { connect, type Socket } from "node:net"
import { parseArgs } from "node:util"
import { Client, type Action, type Element, type Tree } from "osc508"
import { encode, key, parse, type Command } from "./raw.ts"

export type Node = { id: number; [field: string]: any }
type Op = { op: string; nodes?: Node[]; focus?: number; top?: Record<string, any>; [field: string]: any }
type Step = { name: string; summary: string; draw: boolean; ops: Op[] }
type Case = { id: string; title: string; section: string; why: string; raw: boolean; quiet: boolean; steps: Step[] }
type Noted = { node: number; do: string; [field: string]: any }

const cases: Case[] = JSON.parse(readFileSync(new URL("../../cases/cases.json", import.meta.url), "utf8"))
const leak = "wallpaper"

const write = (data: string) => void process.stdout.write(data)
const sleep = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms))

class Program {
  /** Send every case without the library. */
  readonly #allRaw: boolean
  readonly #client: Client
  /** Whether the case is sent without the library. */
  #raw = false
  #enabled = false

  #at = -1
  #step = -1
  #title = ""
  #inline = false
  #picked = 0

  #nodes = new Map<number, Node>()
  #focus = 1
  #top: Record<string, any> = {}
  #behaviour: Record<string, any> = {}
  #query = ""
  #current = 0

  #typed: string[] = []
  #actions: Noted[] = []
  #demands: { reason: number }[] = []

  #chunk = 4096
  /** The session's key, for raw cases. */
  #session = ""
  #started?: () => void
  #seq = 0
  #group = 0
  #ignoring = false

  #jobs: Promise<unknown> = Promise.resolve()
  #input = ""
  #stop!: () => void
  readonly stopped = new Promise<void>((resolve) => (this.#stop = resolve))

  constructor(allRaw: boolean) {
    this.#allRaw = allRaw
    this.#client = new Client({
      name: "acid",
      write,
      textActions: true,
      onDemand: () => this.#do(() => this.#publish()),
      onAction: (action) => this.#do(() => this.#act(noted(action))),
    })
  }

  /** Runs jobs one at a time, because some wait for the terminal. */
  #do(job: () => unknown) {
    this.#jobs = this.#jobs.then(job).catch((error) => {
      process.stderr.write(`${error?.stack ?? error}\n`)
    })
    return this.#jobs
  }

  async supported() {
    this.#client.start()
    for (let i = 0; i < 300 && this.#client.supported === undefined; i++) await sleep(10)
    return this.#client.supported === true
  }

  async close() {
    await this.#jobs
    await this.#disable()
    await this.#client.close()
  }

  // Sending

  #tree(): Tree {
    const seen = new Set<number>()
    const place = (id: number): Element[] => {
      const node = this.#nodes.get(id)
      if (!node || seen.has(id)) return []
      seen.add(id)
      return [element(node, (node.children ?? []).flatMap(place))]
    }
    const [root] = place(1)
    return { root: root ?? { role: "generic" }, focus: String(this.#focus), ...this.#top }
  }

  #publish() {
    if (this.#raw || this.#nodes.size === 0) return
    const error = this.#client.publish(this.#tree())
    if (error) process.stderr.write(`${error.message}\n`)
  }

  #send(kind: string, payload: object, full = false, room = this.#chunk - 80) {
    this.#group += 1
    return encode(kind, payload, full, room, this.#group, this.#session)
  }

  #update(full: boolean, nodes: Node[], more: object = {}) {
    this.#seq += 1
    const whole = full ? { full: true, root: 1, focus: this.#focus, name: "acid", ...this.#top } : {}
    return { seq: this.#seq, ...whole, ...more, nodes }
  }

  #full() {
    if (!this.#raw) return this.#publish()
    if (this.#enabled) write(this.#send("update", this.#update(true, [...this.#nodes.values()]), true).join(""))
  }

  #show(nodes: Node[], focus = 1, top: Record<string, any> = {}) {
    this.#nodes = new Map(nodes.map((node) => [node.id, node]))
    this.#focus = focus
    this.#top = top
  }

  #patch(nodes: Node[], { focus, top, removed, draw = true }: Partial<Op> = {}) {
    for (const node of nodes) this.#nodes.set(node.id, node)
    for (const id of removed ?? []) this.#nodes.delete(id)
    this.#focus = focus ?? this.#focus
    this.#top = { ...this.#top, ...top }
    this.#prune()
    if (draw) this.#draw()
    if (!this.#raw) this.#publish()
    else if (this.#enabled) write(this.#send("update", this.#update(false, nodes, { removed, focus, ...top })).join(""))
  }

  #prune() {
    const seen = new Set<number>()
    const visit = (id: number) => {
      const node = this.#nodes.get(id)
      if (!node || seen.has(id)) return
      seen.add(id)
      for (const child of node.children ?? []) visit(child)
    }
    visit(1)
    for (const id of this.#nodes.keys()) if (!seen.has(id)) this.#nodes.delete(id)
  }

  #announce(text: string, priority: "polite" | "assertive") {
    if (!this.#raw) this.#client.announce(text, priority)
    else if (this.#enabled) write(this.#send("announce", { text, priority }).join(""))
  }

  async #enable(actions = true, text = true) {
    this.#enabled = true
    if (!this.#raw) return this.#client.resume()
    // Every sequence has to repeat the key that comes back (§6.2).
    const started = new Promise<void>((resolve) => (this.#started = resolve))
    write("\x1b[?2508h")
    await Promise.race([started, sleep(1000)])
    write(`${actions ? "\x1b[?2509h" : ""}${text ? "\x1b[?2510h" : ""}`)
  }

  async #disable() {
    // The library ends its own session and waits for the terminal.
    await this.#client.suspend()
    if (this.#raw && this.#enabled) write("\x1b[?2508l")
    this.#enabled = false
    this.#session = ""
  }

  /** The screen, in which every line has a word that no node has, and labels
   * have dots between their letters. */
  #draw() {
    if (this.#inline) return
    const rows = Array<string>(22).fill("")
    rows[0] = `${this.#title}  (${leak})`
    rows[1] = `${cases[this.#at]?.steps[this.#step]?.name ?? ""}  (${leak})`
    for (const { role, label, value, bounds } of this.#nodes.values()) {
      const row = Array.isArray(bounds) && bounds.length === 4 ? bounds[1] : -1
      if (row < 3 || row >= 21) continue
      const text = [label, value].filter((part) => part !== undefined).join(" ")
      const drawn = Array.from(text).slice(0, 24).map((c) => (c < " " || c > "~" ? "?" : c))
      rows[row] = `${role}: ${drawn.join(".")}  (${leak})`
    }
    write(`\x1b[H${rows.map((row) => `${row.slice(0, 78)}\x1b[K\r\n`).join("")}\x1b[J`)
  }

  // Cases

  /** A clean screen and no session, whatever the last case did. */
  async #fresh(raw: boolean) {
    await this.#disable()
    write("\x1b[?2026l\x1b[?1049l\x1b[?1049h\x1b[H\x1b[2J")
    this.#raw = raw || this.#allRaw
    this.#show([])
    this.#behaviour = {}
    this.#query = ""
    this.#current = 0
    this.#inline = this.#ignoring = false
    this.#typed = []
    this.#actions = []
    this.#demands = []
  }

  async #go(at: number) {
    const { id, title, raw, quiet } = cases[at]
    await this.#fresh(raw)
    this.#at = at
    this.#step = -1
    this.#title = `${id}: ${title}`
    if (!quiet) await this.#enable()
    await this.#next()
  }

  /** Moves to the next step. False when the case has no more. */
  async #next() {
    const step = cases[this.#at]?.steps[this.#step + 1]
    if (!step) return false
    this.#step += 1
    for (const op of step.ops) await this.#perform(op)
    if (step.draw) this.#draw()
    return true
  }

  async #perform(op: Op) {
    const nodes = structuredClone(op.nodes ?? [])
    switch (op.op) {
      case "show":
        this.#show(nodes, op.focus, op.top)
        this.#draw()
        return this.#full()
      case "hold":
        return this.#show(nodes, op.focus, op.top)
      case "patch":
        return this.#patch(nodes, op)
      case "full":
        return this.#full()
      case "announce":
        return this.#announce(op.text, op.priority)
      case "write":
        return write(op.data.replaceAll(":k=KEY", this.#session))
      case "sleep":
        return sleep(op.ms)
      case "disable":
        return this.#disable()
      case "enable":
        return this.#enable(op.actions, op.text)
      case "inline":
        this.#inline = true
        return
      case "behave":
        this.#behaviour = op
        if (op.kind === "filter") this.#filter(true)
        return
      case "keys":
        if (this.#typed.length === 0) for (const k of op.keys) this.#behave(k)
        this.#typed = []
        return
      case "forget":
        this.#actions = []
        this.#demands = []
        return
      case "want":
        return write("\x1b[?2509h")
      case "pretend":
        this.#enabled = op.on
        return
      case "skip":
        this.#seq += op.n
        return
      case "ignore":
        this.#ignoring = op.on
        return
      case "message": {
        const sent = this.#send("update", this.#update(op.full, nodes), op.full, op.room)
        if (op.same_seq) this.#seq -= 1
        for (const part of sent.slice(0, sent.length - (op.drop ?? 0))) write(part + (op.between ?? ""))
        return
      }
      default:
        throw new Error(`no operation ${op.op}`)
    }
  }

  // What the cases that take input do with it

  #behave(k: string) {
    const { kind, items, id } = this.#behaviour
    const by = k === "\x1b[A" ? -1 : k === "\x1b[B" ? 1 : 0
    const typed = Array.from(k).length === 1 && k >= " " && k !== "\x7f"
    if (kind === "list" && by) {
      const to = items[Math.min(Math.max(items.indexOf(this.#focus) + by, 0), items.length - 1)]
      this.#patch(items.map((i: number) => ({ ...this.#nodes.get(i)!, selected: i === to })), { focus: to })
    } else if (kind === "text") {
      const node = this.#nodes.get(id)!
      const text = Array.from(node.value as string)
      let at: number = node.sel.focus
      if (k === "\x7f" && at > 0) text.splice(--at, 1)
      else if (k === "\x1b[D") at = Math.max(at - 1, 0)
      else if (k === "\x1b[C") at = Math.min(at + 1, text.length)
      else if (typed) text.splice(at++, 0, k)
      this.#patch([{ ...node, value: text.join(""), sel: { anchor: at, focus: at } }])
    } else if (kind === "filter") {
      if (k === "\x7f") this.#query = this.#query.slice(0, -1)
      else if (by) this.#current = Math.max(this.#current + by, 0)
      else if (typed) {
        this.#query += k
        this.#current = 0
      }
      this.#filter()
    }
  }

  #filter(whole = false) {
    const names: string[] = this.#behaviour.names
    const shown = names.filter((name) => name.includes(this.#query))
    this.#current = Math.min(this.#current, Math.max(shown.length - 1, 0))
    const items = shown.map((name, i) => ({
      id: 10 + names.indexOf(name), role: "option", label: name, pos: i + 1, size: shown.length,
      selected: i === this.#current, actions: ["click"], bounds: [0, 6 + i, 60, 1],
    }))
    const end = Array.from(this.#query).length
    const nodes: Node[] = [
      { id: 1, role: "group", label: "Finder", children: [2, 3, 4] },
      {
        id: 2, role: "combobox", label: "Search", value: this.#query, sel: { anchor: end, focus: end }, controls: [4],
        expanded: items.length > 0, ...(items.length > 0 && { active: items[this.#current].id }),
        actions: ["set_value", "set_selection"], bounds: [0, 4, 60, 1],
      },
      { id: 3, role: "status", label: `${items.length} results`, bounds: [0, 5, 60, 1] },
      { id: 4, role: "listbox", label: "Results", ...(items.length > 0 && { children: items.map((item) => item.id) }), bounds: [0, 6, 60, 5] },
      ...items,
    ]
    if (!whole) return this.#patch(nodes)
    this.#show(nodes, 2)
    this.#draw()
    this.#full()
  }

  #act(action: Noted) {
    this.#actions.push(action)
    const { kind, values } = this.#behaviour
    const node = this.#nodes.get(action.node)
    if (this.#at < 0) {
      if (action.do === "click" || action.do === "focus") return this.#choose(action.node - 10, action.do === "click")
    } else if (!node) return
    else if (kind === "slider" && (action.do === "increment" || action.do === "decrement")) {
      const num = Math.min(Math.max(node.num + (action.do === "increment" ? 1 : -1), 0), values.length - 1)
      this.#patch([{ ...node, num, value: values[num] }])
    } else if (kind === "toggle" && (action.do === "expand" || action.do === "collapse"))
      this.#patch([{ ...node, expanded: action.do === "expand" }])
    else if (kind === "filter" && action.do === "set_value") {
      this.#query = action.value ?? ""
      this.#current = 0
      this.#filter()
    }
  }

  // The list of cases

  async index() {
    await this.#fresh(false)
    this.#at = this.#step = -1
    this.#title = "OSC 508 acid test"
    await this.#enable()
    this.#showIndex()
  }

  #choose(at: number, go = false): unknown {
    this.#picked = Math.min(Math.max(at, 0), cases.length - 1)
    return go ? this.#go(this.#picked) : this.#showIndex()
  }

  #showIndex() {
    const first = Math.max(Math.min(this.#picked - 8, cases.length - 16), 0)
    const items = cases.slice(first, first + 16).map(({ id, title }, i) => ({
      id: 10 + first + i, role: "option", label: title, description: id, pos: first + i + 1, size: cases.length,
      selected: first + i === this.#picked, actions: ["click", "focus"], bounds: [0, 4 + i, 78, 1],
    }))
    const list = { id: 2, role: "listbox", label: "Cases", children: items.map((item) => item.id), bounds: [0, 4, 78, 16] }
    this.#show([{ id: 1, role: "group", label: this.#title, children: [2] }, list, ...items], 10 + this.#picked)
    this.#draw()
    this.#full()
  }

  start(id?: string) {
    return this.#do(() => (id ? this.#go(cases.findIndex((c) => c.id === id)) : this.index()))
  }

  // Input

  feed(data: string) {
    this.#client.feed(data)
    const { messages, rest } = parse(this.#input + data)
    this.#input = rest
    for (const message of messages) {
      if ("key" in message) this.#do(() => this.#key(message.key))
      else if ("chunk" in message) {
        // Not a job, because the one that starts a session waits for it.
        this.#chunk = message.chunk
        this.#session = message.session
        this.#started?.()
      }
      else if ("reason" in message)
        this.#do(() => {
          this.#demands.push({ reason: message.reason })
          if (this.#raw && !this.#ignoring && this.#nodes.size > 0) this.#full()
        })
      else this.#do(() => this.#raw && this.#act(message))
    }
  }

  async #key(k: string) {
    const command: Command | undefined = key(k)
    if (command === "quit") return this.#stop()
    if (command === "list") return this.index()
    if (this.#at < 0) {
      if (k === "\x1b[A" || k === "k") this.#choose(this.#picked - 1)
      else if (k === "\x1b[B" || k === "j") this.#choose(this.#picked + 1)
      else if (k === "\r" || command === "next") await this.#choose(this.#picked, true)
    } else if (command === "next") {
      if (await this.#next()) return
      if (this.#at + 1 < cases.length) await this.#go(this.#at + 1)
      else await this.index()
    } else if (command === "previous") await this.#go(Math.max(this.#at - 1, 0))
    else if (command === "again") await this.#go(this.#at)
    else if (command === "expected") {
      const { name, summary } = cases[this.#at].steps[this.#step]
      this.#announce(`${name}. ${summary}`, "assertive")
    } else {
      this.#typed.push(k)
      this.#behave(k)
    }
  }

  // What runner/run.py asks for

  listen(socket: Socket) {
    let buffer = ""
    socket.on("data", (data) => {
      const lines = (buffer + data).split("\n")
      buffer = lines.pop()!
      for (const line of lines)
        this.#do(async () => {
          const reply = await this.#answer(JSON.parse(line)).catch((error) => ({ error: String(error?.stack ?? error) }))
          socket.write(`${JSON.stringify(reply)}\n`)
        })
    })
    socket.on("close", () => this.#stop())
    socket.on("error", () => this.#stop())
  }

  async #answer(q: { cmd: string; case?: string }) {
    if (q.cmd === "go") await this.#go(cases.findIndex((c) => c.id === q.case))
    else if (q.cmd === "next") return { done: !(await this.#next()) }
    else if (q.cmd === "quit") this.#stop()
    else if (q.cmd === "state")
      return {
        nodes: [...this.#nodes.values()], focus: this.#focus, top: this.#top, enabled: this.#enabled,
        raw: this.#raw, typed: this.#typed, actions: this.#actions, demands: this.#demands,
      }
    return { done: false }
  }
}

/** A node as the library takes it, with its id as its key. */
function element(node: Node, children: Element[]): Element {
  const { id, children: _, sel, custom_actions, labelled_by, described_by, active, controls, bounds, protected: secret, ...same } = node
  const keys = (ids?: number[]) => ids?.map(String)
  return {
    ...(same as unknown as Element),
    key: String(id),
    children,
    secret,
    bounds: bounds && { col: bounds[0], row: bounds[1], cols: bounds[2], rows: bounds[3] },
    selection: sel,
    customActions: custom_actions,
    labelledBy: keys(labelled_by),
    describedBy: keys(described_by),
    controls: keys(controls),
    activeDescendant: active === undefined ? undefined : String(active),
  }
}

/** An action as the raw parser gives it. */
function noted(action: Action): Noted {
  const base = { node: Number(action.key), do: action.name }
  if (action.name === "custom") return { ...base, id: action.customId }
  if (action.name === "set_selection") return { ...base, ...action.selection }
  if (action.name === "set_value") return { ...base, value: action.value, num: action.num }
  return base
}

const { values: options } = parseArgs({
  options: {
    case: { type: "string" },
    list: { type: "boolean" },
    raw: { type: "boolean", default: false },
    control: { type: "string" },
  },
})
if (options.list) {
  for (const { id, section, title, why } of cases) console.log(`${id.padEnd(22)} §${section.padEnd(8)} ${title}\n${" ".repeat(22)} ${why}`)
  process.exit()
}
if (options.case && !cases.some((c) => c.id === options.case)) {
  console.error(`No case ${options.case}, see --list`)
  process.exit(2)
}
process.stdin.setRawMode(true)
process.stdin.setEncoding("utf8")
const program = new Program(options.raw)
process.stdin.on("data", (data) => program.feed(String(data)))
write("\x1b[?1049h\x1b[?7l")
const supported = await program.supported()
if (options.control) {
  const socket = connect(options.control)
  program.listen(socket)
  socket.write(`${JSON.stringify({ supported })}\n`)
  await program.stopped
} else if (supported) {
  process.on("SIGTERM", () => process.stdin.emit("data", "\x03"))
  void program.start(options.case)
  await program.stopped
}
await program.close()
write("\x1b[?7h\x1b[?1049l")
if (!supported) console.log("This terminal doesn't support OSC 508.")
process.stdin.setRawMode(false)
process.exit()
