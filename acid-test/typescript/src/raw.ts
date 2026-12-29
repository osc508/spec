// The protocol without the library, for the cases that break its rules.

/** One message, as a list of sequences. */
export function encode(kind: string, payload: object, full: boolean, room: number, group: number, key: string): string[] {
  const text = Buffer.from(JSON.stringify(payload)).toString("base64").replace(/=+$/, "")
  const head = `\x1b]508;t=${kind}${full ? ":f=1" : ""}`
  if (text.length <= room) return [`${head}${key};${text}\x1b\\`]
  const parts = Array.from({ length: Math.ceil(text.length / room) }, (_, i) => text.slice(i * room, (i + 1) * room))
  return parts.map((part, i) => `${head}:i=${group}:n=${i}${i < parts.length - 1 ? ":m=1" : ""}${key};${part}\x1b\\`)
}

const actions = [
  "", "click", "focus", "expand", "collapse", "increment", "decrement", "scroll_into_view", "scroll_up", "scroll_down",
  "show_context_menu", "dismiss", "custom",
]
const input =
  /^(?:\x1b\[\?508;(?<csi>[\d;]*)y|\x1b\]508;t=action:node=(?<node>\d+):do=(?<name>\w+);(?<data>[A-Za-z0-9+/=]*)(?:\x1b\\|\x07)|(?<reply>\x1b\[\?[\d;]*(?:\$y|c))|(?<key>\x1b\[[\d;]*[A-Za-z~]|\x1bO[A-Z]|[^\x1b]))/u
const unfinished = /^\x1b(?:\[[\d;?$]*|O|\](?:[^\x07\x1b]|\x1b(?!\\))*)?$/

/** `session` is the session's key as a sequence repeats it, or nothing if the terminal gives none. */
type Message = { key: string } | { chunk: number; session: string } | { reason: number } | { node: number; do: string; [field: string]: any }

/** The messages in the input, and what isn't finished yet. */
export function parse(text: string): { messages: Message[]; rest: string } {
  const messages: Message[] = []
  while (text) {
    const found = input.exec(text)
    if (!found) {
      if (unfinished.test(text)) break
      text = text.slice(1)
      continue
    }
    text = text.slice(found[0].length)
    const { csi, node, name, data, key } = found.groups!
    if (csi !== undefined) {
      const p = csi.split(";").map(Number)
      if (p[0] === 1 && p.length >= 6) {
        const parts = p.slice(6, 9)
        const valid = parts.length === 3 && parts.every((part) => part > 0 && part < 65536)
        messages.push({ chunk: p[2]! * 1024, session: valid ? `:k=${parts.join(".")}` : "" })
      }
      else if (p[0] === 2) messages.push({ reason: p[1] ?? 0 })
      else if (p[0] === 4 && p.length >= 4)
        messages.push({ node: p[1]! * 65536 + p[2]!, do: actions[p[3]!] ?? String(p[3]), ...(p.length > 4 && { id: p[4] }) })
    } else if (name) messages.push({ ...JSON.parse(Buffer.from(data!, "base64").toString()), node: Number(node), do: name })
    else if (key) messages.push({ key: key.replace(/^\x1bO(?=[ABCD])/, "\x1b[") })
  }
  return { messages, rest: text }
}

export type Command = "next" | "previous" | "again" | "expected" | "list" | "quit"

const commands: Record<Command, string[]> = {
  next: ["\x0e", "\x1bOQ", "\x1b[12~"],
  previous: ["\x10", "\x1bOR", "\x1b[13~"],
  again: ["\x12", "\x1b[15~"],
  expected: ["\x05", "\x1bOS", "\x1b[14~"],
  list: ["\x07", "\x1b[17~"],
  quit: ["\x03", "\x1b[21~"],
}

/** What a key does in every case, if it does. */
export const key = (k: string) => (Object.keys(commands) as Command[]).find((command) => commands[command].includes(k))
