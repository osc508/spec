#!/usr/bin/env node
// Writes the shared test examples: updates.json, messages.json, replies.json and
// trees.json. Edit the examples here, run `node tests/build.mjs`, and commit both.
// README.md says what the files contain and how to use them.
import { writeFileSync } from "node:fs";

const write = (name, cases) => {
  const names = new Set(cases.map((c) => c.name));
  if (names.size !== cases.length) throw new Error(`${name}: two examples share a name`);
  writeFileSync(new URL(name, import.meta.url), `[\n${cases.map((c) => JSON.stringify(c)).join(",\n")}\n]\n`);
  console.log(`${name}: ${cases.length}`);
};

// ---------------------------------------------------------------- updates.json

const updates = [];

// A list box (1) with one option (2). `node` is JSON text added to the option,
// `top` to the update. It has a label unless `node` sets one, so that no example
// but the one about it repeats a field.
const tree = (node = "", top = "") =>
  `{"full":true,"seq":1,"root":1,"focus":2,"name":"t","nodes":[{"id":1,"role":"listbox","children":[2]},{"id":2,"role":"option"${node.includes('"label":') && !node.includes("custom_actions") ? "" : ',"label":"x"'}${node && `,${node}`}}]${top && `,${top}`}}`;
const only = (node) => `{"full":true,"seq":1,"root":1,"focus":1,"name":"t","nodes":[{"id":1,${node}}]}`;

const add = (result) => (section, name, update, expect, before) =>
  updates.push({ name, section, ...(before && { before }), update, result, ...(expect && { expect }) });
const applied = add("applied");
const rejected = add("rejected");
const incomplete = add("incomplete");

// The option's field is ignored: the update applies as if it weren't there.
const ignored = (section, name, field, json) => applied(section, name, tree(`"${field}":${json}`), { nodes: { 2: { [field]: null } } });
const kept = (section, name, field, json, value = JSON.parse(json)) =>
  applied(section, name, tree(`"${field}":${json}`), { nodes: { 2: { [field]: value } } });

applied("8.2", "a full update", tree(), { root: 1, focus: 2, name: "t", presentation: "replace", region: null, nodes: { 1: { role: "listbox", children: [2] }, 2: { role: "option", label: "x" } } });
applied("8.1", "a full update can start at any seq", tree().replace('"seq":1', '"seq":7'), { seq: 7 });

// Numbers
kept("8.6", "bounds", "bounds", "[1,0,3,1]");
kept("8.6", "bounds written as 1.0 are whole numbers", "bounds", "[1.0,0,3,1]", [1, 0, 3, 1]);
ignored("8.6", "fractional bounds", "bounds", "[0.5,0,3,1]");
kept("8.6", "bounds that start left of the region", "bounds", "[-1,0,3,1]");
ignored("8.6", "bounds with a negative width", "bounds", "[0,0,-3,1]");
ignored("8.6", "bounds with three numbers", "bounds", "[0,0,3]");
ignored("8.6", "bounds that aren't an array", "bounds", '"0,0,3,1"');
kept("8.6", "num with a fraction", "num", "0.5");
ignored("8.6", "num as a string", "num", '"5"');
kept("8.6", "pos and size", "pos", "2");
kept("8.6", "pos written as 2.0 is a whole number", "pos", "2.0", 2);
ignored("8.6", "pos of 0", "pos", "0");
ignored("8.6", "negative pos", "pos", "-1");
ignored("8.6", "fractional pos", "pos", "1.5");
ignored("8.6", "pos as a string", "pos", '"1"');
ignored("8.6", "pos above the largest id", "pos", "4294967296");
applied("8.6", "pos larger than size is kept", tree('"pos":9,"size":3'), { nodes: { 2: { pos: 9, size: 3 } } });
ignored("8.6", "level of 0", "level", "0");
kept("8.6", "row counts from 0", "row", "0");
ignored("8.6", "negative row", "row", "-1");

// Names and flags
ignored("8.6", "unknown live value", "live", '"loud"');
ignored("8.6", "unknown checked value", "checked", '"yes"');
kept("8.6", "checked mixed", "checked", '"mixed"');
ignored("8.6", "selected as a string", "selected", '"true"');
applied("8.6", "secret that isn't a boolean counts as true", only('"role":"textbox","secret":"yes","value":"hunter2"'), { nodes: { 1: { secret: true, value: null } } });
applied("12.3", "a secret node's value is dropped", only('"role":"textbox","secret":true,"value":"hunter2","selection":{"anchor":7,"focus":7}'), { nodes: { 1: { secret: true, value: null, selection: null } } });
applied("7.6", "unknown role", only('"role":"carousel","label":"x"'), { nodes: { 1: { label: "x" } } });
applied("8.6", "no role", only('"label":"x"'), { nodes: { 1: { role: "generic", label: "x" } } });
applied("8.6", "role that isn't a string", only('"role":5,"label":"x"'), { nodes: { 1: { role: "generic", label: "x" } } });
applied("7.3", "unknown field", tree('"shiny":1'), { nodes: { 2: { label: "x" } } });
applied("8.6", "the last of two fields with one name wins", tree('"pos":1,"pos":2'), { nodes: { 2: { pos: 2 } } });

// null
for (const field of ["num", "label", "busy", "actions", "children", "live", "bounds"])
  ignored("8.6", `null ${field}`, field, "null");
applied("8.6", "null removed", tree("", '"removed":null'), { focus: 2 });
applied("8.6", "null presentation", tree("", '"presentation":null'), { presentation: "replace" });
rejected("8.6", "null focus in a full update", tree().replace('"focus":2', '"focus":null'));

// Text
ignored("8.6", "label that isn't a string", "label", "5");
rejected("12.1", "newline in a label", tree('"label":"a\\nb"'));
rejected("12.1", "escape character in a label", tree('"label":"a\\u001b[31mb"'));
rejected("12.1", "C1 control character in a label", tree('"label":"a\\u009bb"'));
rejected("12.1", "newline in a single-line value", only('"role":"textbox","value":"a\\nb"'));
applied("12.1", "newline and tab in a multiline value", only('"role":"textbox","multiline":true,"value":"a\\n\\tb"'), { nodes: { 1: { value: "a\n\tb" } } });
for (const role of ["document", "code", "log"])
  applied("12.1", `newline in a ${role} value`, only(`"role":"${role}","value":"a\\nb"`), { nodes: { 1: { value: "a\nb" } } });
rejected("12.1", "newline in a multiline node's label", only('"role":"textbox","multiline":true,"label":"a\\nb"'));
applied("12.1", "bidirectional controls become zero width spaces", tree('"label":"a\\u202eb\\u2066c"'), { nodes: { 2: { label: "a\u200bb\u200bc" } } });
applied("13", "label of 1024 bytes", tree(`"label":"${"a".repeat(1024)}"`), { nodes: { 2: { label: "a".repeat(1024) } } });
rejected("13", "label of 1025 bytes", tree(`"label":"${"a".repeat(1025)}"`));
rejected("13", "label limit counts bytes, not characters", tree(`"label":"${"é".repeat(513)}"`));
applied("13", "value of 16 KiB", only(`"role":"document","value":"${"a".repeat(16384)}"`), { nodes: { 1: { value: "a".repeat(16384) } } });
rejected("13", "value over 16 KiB", only(`"role":"document","value":"${"a".repeat(16385)}"`));
rejected("13", "name over 1024 bytes", tree().replace('"name":"t"', `"name":"${"a".repeat(1025)}"`));
applied("8.6", "empty name", tree().replace('"name":"t"', '"name":""'), { name: "" });
incomplete("3.3", "half of a surrogate pair", tree('"label":"\\ud800"'));

// Actions
applied("8.6", "unknown action", tree('"actions":["click","fly"]'), { nodes: { 2: { actions: ["click"] } } });
applied("8.6", "action that isn't a string", tree('"actions":["click",2]'), { nodes: { 2: { actions: ["click"] } } });
ignored("8.6", "actions that aren't an array", "actions", '"click"');
applied("8.6", "custom action with id 0", tree('"custom_actions":[{"id":0,"label":"a"},{"id":1,"label":"b"}]'), { nodes: { 2: { custom_actions: [{ id: 1, label: "b" }] } } });
applied("8.6", "custom action with id 65536", tree('"custom_actions":[{"id":65536,"label":"a"},{"id":65535,"label":"b"}]'), { nodes: { 2: { custom_actions: [{ id: 65535, label: "b" }] } } });
applied("8.6", "custom action without a label", tree('"custom_actions":[{"id":1},{"id":2,"label":"b"}]'), { nodes: { 2: { custom_actions: [{ id: 2, label: "b" }] } } });
rejected("13", "17 custom actions", tree(`"custom_actions":[${Array.from({ length: 17 }, (_, i) => `{"id":${i + 1},"label":"a"}`)}]`));

// References
applied("8.6", "caret past the end of the value", only('"role":"textbox","value":"ab","selection":{"anchor":9,"focus":9}'), { nodes: { 1: { value: "ab" } } });
applied("8.6", "selection without focus", only('"role":"textbox","value":"ab","selection":{"anchor":1}'), { nodes: { 1: { value: "ab", selection: null } } });
applied("8.6", "active_descendant names a missing node", tree('"active_descendant":77'), { nodes: { 2: { label: "x" } } });
applied("8.6", "controls names a missing node", tree('"controls":[77]'), { nodes: { 2: { label: "x" } } });
applied("8.6", "controls contains 0", tree('"controls":[0]'), { nodes: { 2: { label: "x" } } });
applied("8.6", "controls contains something that isn't an id", tree('"controls":["a"]'), { nodes: { 2: { label: "x" } } });
{
  // A group (1) with texts 2 to 21.
  const ids = Array.from({ length: 20 }, (_, i) => i + 2);
  const related = (field, value) =>
    JSON.stringify({ full: true, seq: 1, root: 1, focus: 1, name: "t", nodes: [{ id: 1, role: "group", children: ids, [field]: value }, ...ids.map((id) => ({ id, role: "text", label: "x" }))] });
  for (const field of ["labelled_by", "described_by", "controls"]) {
    applied("8.6", `${field} with 16 ids`, related(field, ids.slice(0, 16)), { nodes: { 1: { [field]: ids.slice(0, 16) } } });
    applied("8.6", `only the first 16 ids of ${field} count`, related(field, ids), { nodes: { 1: { [field]: ids.slice(0, 16) } } });
    applied("8.6", `repeated ids in ${field} count once`, related(field, [...ids.slice(0, 15), ...ids.slice(0, 15), 17, 18]), { nodes: { 1: { [field]: ids.slice(0, 16) } } });
  }
}
applied("8.1", "focus names a missing node", tree().replace('"focus":2', '"focus":99'), { focus: 1 });
applied("8.6", "focus of 0", tree().replace('"focus":2', '"focus":0'), { focus: 1 });

// Region and presentation
applied("7.5", "null region", tree("", '"region":null'), { region: null });
applied("7.5", "region without a cursor", tree("", '"region":{"rows":5}'), { region: { rows: 5, cursor: 4 } });
applied("8.6", "region with 0 rows", tree("", '"region":{"rows":0}'), { region: null });
applied("8.6", "region whose cursor is outside it", tree("", '"region":{"rows":2,"cursor":5}'), { region: { rows: 2, cursor: 1 } });
applied("8.6", "unknown presentation", tree("", '"presentation":"overlay"'), { presentation: "replace" });

// Structure
rejected("8.1", "full update without a root", '{"full":true,"seq":1,"focus":1,"name":"t","nodes":[{"id":1,"role":"group"}]}');
rejected("8.1", "full update without a focus", '{"full":true,"seq":1,"root":1,"name":"t","nodes":[{"id":1,"role":"group"}]}');
rejected("8.1", "full update without a name", '{"full":true,"seq":1,"root":1,"focus":1,"nodes":[{"id":1,"role":"group"}]}');
rejected("8.6", "no seq", tree().replace('"seq":1,', ""));
rejected("8.6", "fractional seq", tree().replace('"seq":1', '"seq":1.5'));
rejected("8.6", "node without an id", '{"full":true,"seq":1,"root":1,"focus":1,"name":"t","nodes":[{"id":1,"role":"group"},{"role":"text"}]}');
rejected("7.2", "node with id 0", '{"full":true,"seq":1,"root":0,"focus":0,"name":"t","nodes":[{"id":0,"role":"group"}]}');
rejected("7.2", "node with id 4294967296", '{"full":true,"seq":1,"root":4294967296,"focus":1,"name":"t","nodes":[{"id":4294967296,"role":"group"}]}');
applied("7.2", "node with id 4294967295", '{"full":true,"seq":1,"root":4294967295,"focus":4294967295,"name":"t","nodes":[{"id":4294967295,"role":"group"}]}', { focus: 4294967295 });
rejected("8.6", "node that isn't an object", '{"full":true,"seq":1,"root":1,"focus":1,"name":"t","nodes":[{"id":1,"role":"group"},5]}');
rejected("8.6", "nodes that aren't an array", '{"full":true,"seq":1,"root":1,"focus":1,"name":"t","nodes":{"id":1,"role":"group"}}');
rejected("8.6", "children that aren't an array", only('"role":"group","children":2'));
rejected("8.6", "child that isn't an id", '{"full":true,"seq":1,"root":1,"focus":1,"name":"t","nodes":[{"id":1,"role":"group","children":["2"]},{"id":2,"role":"text"}]}');
rejected("7.2", "two nodes with one id", '{"full":true,"seq":1,"root":1,"focus":1,"name":"t","nodes":[{"id":1,"role":"group"},{"id":1,"role":"list"}]}');
rejected("8.3", "missing child", only('"role":"group","children":[5]'));
rejected("8.3", "missing root", '{"full":true,"seq":1,"root":9,"focus":1,"name":"t","nodes":[{"id":1,"role":"group"}]}');
rejected("8.3", "node with two parents", '{"full":true,"seq":1,"root":1,"focus":1,"name":"t","nodes":[{"id":1,"role":"group","children":[2,3]},{"id":2,"role":"group","children":[4]},{"id":3,"role":"group","children":[4]},{"id":4,"role":"text"}]}');
rejected("8.3", "child listed twice", '{"full":true,"seq":1,"root":1,"focus":1,"name":"t","nodes":[{"id":1,"role":"group","children":[2,2]},{"id":2,"role":"text"}]}');
rejected("8.3", "cycle", '{"full":true,"seq":1,"root":1,"focus":1,"name":"t","nodes":[{"id":1,"role":"group","children":[2]},{"id":2,"role":"group","children":[1]}]}');
applied("8.3", "unreachable node", '{"full":true,"seq":1,"root":1,"focus":1,"name":"t","nodes":[{"id":1,"role":"group"},{"id":2,"role":"list"}]}', { nodes: { 1: { role: "group" }, 2: null } });
const chain = (depth) => `{"full":true,"seq":1,"root":1,"focus":1,"name":"t","nodes":[${Array.from({ length: depth }, (_, i) => `{"id":${i + 1},"role":"group"${i + 1 < depth ? `,"children":[${i + 2}]` : ""}}`)}]}`;
applied("13", "tree 64 levels deep", chain(64), { focus: 1 });
rejected("13", "tree 65 levels deep", chain(65));

// Payloads that don't decode
incomplete("3.3", "payload cut short", tree().slice(0, -9));
incomplete("3.3", "payload that isn't an object", "[]");

// Incremental updates
const base = ['{"full":true,"seq":1,"root":1,"focus":3,"name":"t","region":{"rows":5,"cursor":0},"presentation":"supplement","nodes":[{"id":1,"role":"group","children":[2,3]},{"id":2,"role":"text","label":"a","children":[4]},{"id":3,"role":"option","label":"b","selected":true},{"id":4,"role":"text"}]}'];
applied("8.3", "a node is replaced whole", '{"seq":2,"nodes":[{"id":3,"role":"option","label":"c"}]}', { seq: 2, focus: 3, nodes: { 3: { label: "c", selected: null }, 2: { label: "a" } } }, base);
applied("8.1", "absent fields are unchanged", '{"seq":2}', { seq: 2, root: 1, focus: 3, name: "t", presentation: "supplement", region: { rows: 5, cursor: 0 } }, base);
applied("8.6", "null fields are unchanged", '{"seq":2,"root":null,"focus":null,"name":null,"presentation":null,"nodes":null}', { root: 1, focus: 3, name: "t", presentation: "supplement" }, base);
applied("7.5", "null region means fullscreen", '{"seq":2,"region":null}', { region: null }, base);
applied("8.6", "an invalid presentation is unchanged", '{"seq":2,"presentation":"overlay"}', { presentation: "supplement" }, base);
applied("8.6", "an invalid region is unchanged", '{"seq":2,"region":{"rows":-1}}', { region: { rows: 5, cursor: 0 } }, base);
rejected("8.6", "an invalid root", '{"seq":2,"root":"1"}', undefined, base);
applied("8.3", "nodes no longer reachable go", '{"seq":2,"nodes":[{"id":1,"role":"group","children":[3]}]}', { nodes: { 2: null, 4: null, 3: { label: "b" } } }, base);
applied("8.1", "focus falls back when its node is removed", '{"seq":2,"nodes":[{"id":1,"role":"group","children":[2]}],"removed":[3]}', { focus: 1, nodes: { 3: null } }, base);
applied("8.6", "removed names a missing node", '{"seq":2,"removed":[77,0]}', { seq: 2 }, base);
rejected("8.6", "removed that isn't an array", '{"seq":2,"removed":4}', undefined, base);
rejected("8.3", "removed node still has a parent", '{"seq":2,"removed":[4]}', undefined, base);
rejected("8.4", "skipped seq", '{"seq":3}', undefined, base);
rejected("8.4", "repeated seq", '{"seq":1}', undefined, base);
rejected("8.4", "incremental update with no tree", '{"seq":1,"nodes":[{"id":1,"role":"group"}]}');
applied("8.4", "a full update can repeat a seq", tree(), { seq: 1, focus: 2, region: null, presentation: "replace" }, base);

write("updates.json", updates);

// --------------------------------------------------------------- messages.json

const messages = [];
const b64 = (s) => Buffer.from(s).toString("base64").replace(/=+$/, "");
const key = "12345.54321.33333"; // README.md tells terminals to start the session with this one
const keyless = (params, payload, end = "\x1b\\") => `\x1b]508;${params}${payload === undefined ? "" : `;${payload}`}${end}`;
const osc = (params, payload, end) => keyless(`${params}:k=${key}`, payload, end);
const numbered = (seq) => `{"full":true,"seq":${seq},"root":1,"focus":1,"name":"t","nodes":[{"id":1,"role":"group"}]}`;
const full = (seq, end) => osc("t=update:f=1", b64(numbered(seq)), end);
const say = (text, extra = {}) => osc("t=announce", b64(JSON.stringify({ text, ...extra })));
const hi = { text: "hi", priority: "polite" };

// `writes` are strings, or [ms to wait first, string].
const message = (section, name, writes, seq, announced = []) =>
  messages.push({ name, section, writes: writes.map((w) => (typeof w === "string" ? { after: 0, bytes: w } : { after: w[0], bytes: w[1] })), expect: { seq, announced } });

const whole = b64(numbered(2));
const part = (i, n, last = 2, extra = "") => {
  const size = Math.ceil(whole.length / (last + 1));
  return osc(`t=update:f=1:i=${i}:n=${n}${n < last ? ":m=1" : ""}${extra}`, whole.slice(n * size, (n + 1) * size));
};

message("3.1", "ends with ST", [full(1)], 1);
message("3.1", "ends with BEL", [full(1, "\x07")], 1);
message("3.1", "padded base64", [osc("t=announce", Buffer.from('{"text":"hi"}').toString("base64"))], null, [hi]);
message("3.1", "base64 without padding", [osc("t=announce", b64('{"text":"hi"}'))], null, [hi]);
message("3.1", "text on both sides", [`abc${full(1)}def`], 1);
message("3.1", "two messages in one write", [full(1) + full(2)], 2);
message("3.1", "unknown type", [full(1), osc("t=shine", whole)], 1);
message("3.1", "no type", [full(1), osc("f=1", whole)], 1);
message("3.1", "unknown key", [osc("t=update:f=1:zz=9", whole)], 2);
message("3.1", "malformed pairs are skipped", [osc("t=update:f=1:junk:=:F=0", whole)], 2);
message("3.1", "the last value of a repeated key wins", [osc("t=announce:f=0:t=update:f=1", whole)], 2);
message("3.1", "f missing from a full update", [full(1), osc("t=update", whole)], 1);
message("3.1", "f on an incremental update", [full(1), osc("t=update:f=1", b64('{"seq":2}'))], 1);
message("4", "clear", [full(1), osc("t=clear")], null);
message("4", "clear with an empty payload", [full(1), osc("t=clear", "")], null);

const bytes = full(1);
message("3.1", "split after ESC", [bytes.slice(0, 1), bytes.slice(1)], 1);
message("3.1", "split in the parameters", [bytes.slice(0, 9), bytes.slice(9)], 1);
message("3.1", "split in the payload", [bytes.slice(0, 60), bytes.slice(60)], 1);
message("3.1", "split inside ST", [bytes.slice(0, -1), bytes.slice(-1)], 1);
message("3.1", "one byte at a time", [...bytes], 1);

message("3.3", "three chunks", [part(1, 0), part(1, 1), part(1, 2)], 2);
message("3.3", "chunks cut partway through a base64 group", [osc("t=update:f=1:i=1:n=0:m=1", whole.slice(0, 5)), osc("t=update:f=1:i=1:n=1", whole.slice(5))], 2);
message("3.3", "one chunk with an id and index", [osc("t=update:f=1:i=1:n=0", whole)], 2);
message("3.3", "an empty last chunk", [osc("t=update:f=1:i=1:n=0:m=1", whole), osc("t=update:f=1:i=1:n=1", "")], 2);
message("3.3", "other output between chunks", [`${part(1, 0)}text\x1b[1m`, part(1, 1), part(1, 2)], 2);
message("3.3", "chunks a second apart", [part(1, 0), [900, part(1, 1)], [900, part(1, 2)]], 2);
message("3.3", "more than a second between chunks", [full(1), part(1, 0), [1500, part(1, 1)], part(1, 2)], 1);
message("3.3", "missing chunk", [full(1), part(1, 0), part(1, 2)], 1);
message("3.3", "repeated chunk", [full(1), part(1, 0), part(1, 0), part(1, 0).replace("n=0", "n=2"), part(1, 2)], 1);
message("3.3", "starts partway through", [full(1), part(1, 1), part(1, 2)], 1);
message("3.3", "interrupted by another message", [full(1), part(1, 0), say("hi"), part(1, 1), part(1, 2)], 1, [hi]);
message("3.3", "interrupted by another chunked message", [part(1, 0), part(2, 0), part(2, 1), part(1, 1), part(2, 2)], null);
message("3.3", "starts again after being discarded", [part(1, 0), part(2, 0), part(2, 1), part(2, 2)], 2);
message("3.3", "chunk without an index", [full(1), osc("t=update:f=1:i=1:m=1", whole.slice(0, 40)), osc("t=update:f=1:i=1:n=1", whole.slice(40))], 1);
message("3.1", "index with a sign", [full(1), osc("t=update:f=1:i=1:n=+0:m=1", whole.slice(0, 40)), osc("t=update:f=1:i=1:n=1", whole.slice(40))], 1);

// An announcement in a sequence of exactly n bytes, padded with ignored fields.
const sized = (n) => {
  const params = "t=announce:zz=1"; // unpadded base64 can't leave 1 over 4, and with this neither length does
  const room = n - osc(params, "").length;
  for (let k = 0; k < n; k++) {
    const payload = b64(`{"text":"hi","x":"${"a".repeat(k)}"}`);
    if (payload.length === room) return osc(params, payload);
  }
  throw new Error(`No payload makes a sequence of ${n} bytes`);
};
message("3.3", "sequence of 4096 bytes", [sized(4096)], null, [hi]);
message("3.3", "sequence over 4096 bytes", [sized(4098)], null);

message("3.3", "an update that isn't base64 leaves the tree alone", [full(1), osc("t=update:f=1", "!!!!")], 1);
message("3.1", "whitespace in base64", [full(1), osc("t=update:f=1", `${whole.slice(0, 8)} ${whole.slice(8)}`)], 1);
message("3.3", "an update that isn't JSON leaves the tree alone", [full(1), osc("t=update:f=1", b64('{"full":true,'))], 1);
message("8.4", "a rejected full update drops the tree", [full(1), osc("t=update:f=1", b64(numbered(2).replace('"root":1', '"root":9')))], null);
message("8.4", "a rejected incremental update leaves the tree alone", [full(1), osc("t=update", b64('{"seq":5}'))], 1);
message("8.4", "incremental updates are ignored until a full one", [full(1), osc("t=update", b64('{"seq":5}')), osc("t=update", b64('{"seq":2}'))], 1);
message("8.4", "a full update recovers", [full(1), osc("t=update", b64('{"seq":5}')), full(6), osc("t=update", b64('{"seq":7}'))], 7);

message("4", "assertive announcement", [say("hi", { priority: "assertive" })], null, [{ text: "hi", priority: "assertive" }]);
message("4", "unknown priority is polite", [say("hi", { priority: "shout" })], null, [hi]);
message("4", "null priority is polite", [say("hi", { priority: null })], null, [hi]);
message("4", "announcement without text", [osc("t=announce", b64('{"priority":"polite"}'))], null);
message("12.1", "control character in an announcement", [say("a\nb")], null);
message("13", "announcement over 1024 bytes", [say("a".repeat(1025))], null);

// Without the right key, a sequence does nothing at all.
const forged = (k) => keyless(`t=update:f=1${k}`, whole);
message("6.2", "update without a key", [forged("")], null);
message("6.2", "update without a key leaves the tree alone", [full(1), forged("")], 1);
message("6.2", "clear without a key", [full(1), keyless("t=clear")], 1);
message("6.2", "announcement without a key", [keyless("t=announce", b64('{"text":"hi"}'))], null);
message("6.2", "wrong key", [full(1), forged(":k=12345.54321.33334")], 1);
message("6.2", "part of the key", [full(1), forged(":k=12345.54321"), forged(":k=12345"), forged(":k=")], 1);
message("6.2", "key with more after it", [full(1), forged(`:k=${key}.1`), forged(`:k=${key}0`)], 1);
message("6.2", "key with leading zeros", [full(1), forged(":k=012345.54321.33333")], 1);
message("6.2", "key with a sign", [full(1), forged(":k=+12345.54321.33333")], 1);
message("6.2", "key before the type", [keyless(`k=${key}:t=update:f=1`, whole)], 2);
message("6.2", "the last of two keys counts", [full(1), forged(`:k=${key}:k=1.1.1`)], 1);
message("6.2", "the right key after a wrong one", [forged(`:k=1.1.1:k=${key}`)], 2);
message("6.2", "one chunk without the key", [full(1), part(1, 0), part(1, 1).replace(`:k=${key}`, ""), part(1, 2)], 1);
message("6.2", "a message without the key doesn't interrupt chunks", [part(1, 0), forged(""), keyless("t=clear"), part(1, 1), part(1, 2)], 2);
message("6.2", "a chunk without the key doesn't interrupt chunks", [part(1, 0), keyless("t=update:f=1:i=2:n=0:m=1", whole.slice(0, 40)), part(1, 1), part(1, 2)], 2);

write("messages.json", messages);

// ---------------------------------------------------------------- replies.json

const replies = [];
const reply = (section, name, reads, expect, node) =>
  replies.push({ name, section, ...(node && { node }), reads: Array.isArray(reads) ? reads : [reads], expect });
const demand = (reason = 0) => ({ kind: "demand", reason });
const act = (node, action, extra) => ({ kind: "action", node, action, ...extra });
const text = (params, data, end = "\x1b\\") => `\x1b]508;t=action:${params};${Buffer.from(data).toString("base64")}${end}`;

reply("5", "demand", "\x1b[?508;2y", [demand()]);
reply("5", "demand with reason 0", "\x1b[?508;2;0y", [demand()]);
reply("5", "demand with reason 1", "\x1b[?508;2;1y", [demand(1)]);
reply("5", "demand with an empty reason", "\x1b[?508;2;y", [demand()]);
reply("5", "demand with an unknown reason", "\x1b[?508;2;9y", [demand()]);
reply("5", "idle", "\x1b[?508;3y", [{ kind: "idle" }]);
reply("5", "unknown kind", "\x1b[?508;9;1y\x1b[?508;3y", [{ kind: "idle" }]);
reply("5", "extra parameters", "\x1b[?508;3;7;7y", [{ kind: "idle" }]);
reply("5.1", "capabilities", "\x1b[?508;1;1;8;1024;10000;7y", [{ kind: "capabilities", chunk: 8192, message: 1048576, nodes: 10000 }]);
reply("5.1", "capabilities below the minimum", "\x1b[?508;1;1;1;1;1;0y", [{ kind: "capabilities", chunk: 4096, message: 262144, nodes: 2000 }]);
reply("5.1", "capabilities from a later version", "\x1b[?508;1;2;4;256;2000;7;99y", [{ kind: "capabilities", chunk: 4096, message: 262144, nodes: 2000 }]);
reply("6.2", "capabilities with a session key", "\x1b[?508;1;1;4;1024;10000;7;12345;54321;33333y", [{ kind: "capabilities", chunk: 4096, message: 1048576, nodes: 10000, key: "12345.54321.33333" }]);
reply("6.2", "the smallest and largest numbers in a key", "\x1b[?508;1;1;4;1024;10000;7;1;65535;1y", [{ kind: "capabilities", chunk: 4096, message: 1048576, nodes: 10000, key: "1.65535.1" }]);
reply("6.2", "a key with more after it", "\x1b[?508;1;1;4;1024;10000;7;1;2;3;4y", [{ kind: "capabilities", chunk: 4096, message: 1048576, nodes: 10000, key: "1.2.3" }]);
reply("6.2", "part of a key", "\x1b[?508;1;1;4;1024;10000;7;1;2y", [{ kind: "capabilities", chunk: 4096, message: 1048576, nodes: 10000 }]);
reply("6.2", "a key with a zero", "\x1b[?508;1;1;4;1024;10000;7;1;0;3y", [{ kind: "capabilities", chunk: 4096, message: 1048576, nodes: 10000 }]);
reply("6.2", "a key with an empty number", "\x1b[?508;1;1;4;1024;10000;7;1;;3y", [{ kind: "capabilities", chunk: 4096, message: 1048576, nodes: 10000 }]);
reply("6.2", "a key with a number that's too large", "\x1b[?508;1;1;4;1024;10000;7;1;65536;3y", [{ kind: "capabilities", chunk: 4096, message: 1048576, nodes: 10000 }]);
reply("9.3", "click", "\x1b[?508;4;0;6;1y", [act(6, "click")]);
reply("3.4", "id above 65535", "\x1b[?508;4;1;2;1y", [act(65538, "click")]);
reply("3.4", "largest id", "\x1b[?508;4;65535;65535;1y", [act(4294967295, "click")]);
reply("9.3", "half of an id above 65535", "\x1b[?508;4;0;65536;1y", []);
reply("9.3", "action on node 0", "\x1b[?508;4;0;0;1y", []);
reply("9.3", "unknown action code", "\x1b[?508;4;0;6;99y", []);
reply("9.3", "custom action", "\x1b[?508;4;0;5;12;3y", [act(5, "custom", { custom_id: 3 })]);
reply("9.3", "custom action without an id", "\x1b[?508;4;0;5;12y", []);
reply("9.3", "custom action 0", "\x1b[?508;4;0;5;12;0y", []);
reply("9.3", "set_value ending with ST", text("node=2:do=set_value", '{"value":"hi"}'), [act(2, "set_value", { value: "hi" })]);
reply("9.3", "set_value ending with BEL", text("node=2:do=set_value", '{"value":"hi"}', "\x07"), [act(2, "set_value", { value: "hi" })]);
reply("9.3", "set_value without base64 padding", text("node=2:do=set_value", '{"value":"hi"}').replace(/=+\x1b/, "\x1b"), [act(2, "set_value", { value: "hi" })]);
reply("9.3", "set_value with a number", text("node=2:do=set_value", '{"num":42}'), [act(2, "set_value", { num: 42 })]);
reply("9.3", "set_value with nothing to set", text("node=2:do=set_value", "{}"), []);
reply("9.3", "set_value with a value that isn't a string", text("node=2:do=set_value", '{"value":5}'), []);
reply("9.3", "set_selection", text("node=2:do=set_selection", '{"anchor":1,"focus":3}'), [act(2, "set_selection", { anchor: 1, focus: 3 })]);
reply("9.3", "set_selection without a focus", text("node=2:do=set_selection", '{"anchor":1}'), []);
reply("9.3", "set_selection with a fraction", text("node=2:do=set_selection", '{"anchor":1.5,"focus":3}'), []);
reply("9.3", "set_selection with offsets written as 1.0", text("node=2:do=set_selection", '{"anchor":1.0,"focus":3.0}'), [act(2, "set_selection", { anchor: 1, focus: 3 })]);
reply("9.3", "set_selection with a negative offset", text("node=2:do=set_selection", '{"anchor":-1,"focus":3}'), []);
reply("9.3", "set_value with null and a number", text("node=2:do=set_value", '{"value":null,"num":4}'), [act(2, "set_value", { num: 4 })]);
reply("3.3", "set_value with half a surrogate pair", text("node=2:do=set_value", '{"value":"\\ud83d"}'), []);
reply("3.3", "set_value that isn't UTF-8", text("node=2:do=set_value", Buffer.from('{"value":"\xff"}', "latin1")), []);
reply("3.3", "text action with every chunk in one sequence", text("node=2:do=set_value:i=1:n=0", '{"value":"hi"}'), [act(2, "set_value", { value: "hi" })]);
reply("3.3", "first chunk of a text action", text("node=2:do=set_value:i=1:n=0:m=1", '{"value":"hi"}'), []);
reply("3.3", "last chunk of a text action, without the first", text("node=2:do=set_value:i=1:n=1", '{"value":"hi"}'), []);
reply("9.3", "text action with something else among the base64", text("node=2:do=set_value", '{"value":"hi"}').replace("eyJ2", "eyJ2!"), []);
reply("9.3", "text action on a node above the largest id", text("node=4294967298:do=set_value", '{"value":"hi"}'), []);
reply("9.3", "text action on a node with a fraction", text("node=2.5:do=set_value", '{"value":"hi"}'), []);
reply("9.3", "text action on a node in hexadecimal", text("node=0x2:do=set_value", '{"value":"hi"}'), []);
reply("9.3", "text action that isn't base64", "\x1b]508;t=action:node=2:do=set_value;!!!!\x1b\\", []);
reply("9.3", "text action with an unknown name", text("node=2:do=sing", '{"value":"hi"}'), []);
reply("9.3", "text action on node 0", text("node=0:do=set_value", '{"value":"hi"}'), []);
reply("9.3", "text action with an unknown key", text("node=2:zz=1:do=set_value", '{"value":"hi"}'), [act(2, "set_value", { value: "hi" })]);
reply("9.3", "text action with a malformed pair", text("node=2:junk:do=set_value", '{"value":"hi"}'), [act(2, "set_value", { value: "hi" })]);
reply("9.3", "control characters are removed from a single-line value", text("node=2:do=set_value", '{"value":"ls\\n\\t\\u001b[2J\\rm"}'), [act(2, "set_value", { value: "ls[2Jm" })], { role: "textbox" });
reply("9.3", "a multiline value keeps newlines and tabs", text("node=2:do=set_value", '{"value":"ls\\n\\t\\u001b[2J\\rm"}'), [act(2, "set_value", { value: "ls\n\t[2Jm" })], { role: "textbox", multiline: true });
reply("3.2", "split after ESC", ["\x1b", "[?508;2y"], [demand()]);
reply("3.2", "split in the parameters", ["\x1b[?50", "8;2;1y"], [demand(1)]);
reply("3.2", "split inside ST", [text("node=2:do=set_value", '{"value":"hi"}').slice(0, -1), "\\"], [act(2, "set_value", { value: "hi" })]);
reply("3.2", "one byte at a time", [..."\x1b[?508;4;0;6;1y"], [act(6, "click")]);
reply("3.2", "among keystrokes", "a\x1b[A\x1b[?508;2yb\x1b[?508;3y", [demand(), { kind: "idle" }]);
reply("3.2", "a sequence cut off by another", "\x1b[?508;2\x1b[?508;3y", [{ kind: "idle" }]);

write("replies.json", replies);

// ----------------------------------------------------------------- trees.json

const trees = [];
// `sent` is what goes on the wire for each of the tree's elements, without `id`.
// Ids count from 1 in reading order, as every library gives them out.
const element = (role, fields = {}, children) => ({ role, ...fields, ...(children && { children }) });
const sends = (section, name, tree, sent, text, extra = {}) =>
  trees.push({
    name,
    section,
    tree,
    update: { seq: 1, full: true, root: 1, focus: 1, name: "t", presentation: "replace", region: null, ...extra, nodes: sent.map((node, i) => ({ id: i + 1, ...node })) },
    format: text,
  });
// One element, whose fields are sent as `sent`.
const one = (section, name, role, fields, sent, text, extra) =>
  sends(section, name, { root: element(role, fields), ...extra }, [{ role, ...sent }], text, extra);

sends(
  "8.2",
  "a list with an option focused",
  { root: element("listbox", { key: "list", label: "Files" }, [element("option", { key: "a", label: "a", selected: true, pos: 1, size: 2, actions: ["click"] }), element("option", { key: "b", label: "b", selected: false, pos: 2, size: 2, actions: ["click"] })]), focus: "a" },
  [
    { role: "listbox", label: "Files", children: [2, 3] },
    { role: "option", label: "a", selected: true, pos: 1, size: 2, actions: ["click"] },
    { role: "option", label: "b", selected: false, pos: 2, size: 2, actions: ["click"] },
  ],
  'listbox "Files"\n  option "a" selected 1/2 [click] *\n  option "b" 2/2 [click]',
  { focus: 2 },
);
// What changed since the example before `then`.
Object.assign(trees.at(-1), {
  then: { root: element("listbox", { key: "list", label: "Files" }, [element("option", { key: "a", label: "a", selected: false, pos: 1, size: 2, actions: ["click"] }), element("option", { key: "b", label: "b", selected: false, pos: 2, size: 2, actions: ["click"] })]), focus: "b" },
  change: { seq: 2, focus: 3, nodes: [{ id: 2, role: "option", label: "a", selected: false, pos: 1, size: 2, actions: ["click"] }] },
});
sends("8.3", "only the focus moves", { root: element("group", {}, [element("button", { key: "a" }), element("button", { key: "b" })]), focus: "a" }, [{ role: "group", children: [2, 3] }, { role: "button" }, { role: "button" }], "group\n  button *\n  button", { focus: 2 });
Object.assign(trees.at(-1), { then: { root: trees.at(-1).tree.root, focus: "b" }, change: { seq: 2, focus: 3 } });
sends("8.5", "nothing changes", { root: element("text", { label: "a" }) }, [{ role: "text", label: "a" }], 'text "a"');
Object.assign(trees.at(-1), { then: trees.at(-1).tree, change: null });
sends("8.1", "a focus that isn't in the tree means the root", { root: element("group", { key: "a" }), focus: "b" }, [{ role: "group" }], "group");
sends(
  "7.2",
  "a second element with the same key",
  { root: element("group", {}, [element("button", { key: "a", label: "1" }), element("button", { key: "a", label: "2" })]) },
  [{ role: "group", children: [2, 3] }, { role: "button", label: "1" }, { role: "button", label: "2" }],
  'group\n  button "1"\n  button "2"',
);
one("7.3", "states", "checkbox", { checked: "mixed", busy: true, disabled: true, required: true, invalid: true, readonly: true }, { checked: "mixed", busy: true, disabled: true, required: true, invalid: true, readonly: true }, "checkbox checked=mixed busy disabled required invalid readonly");
one("7.3", "false isn't the same as absent", "button", { checked: false, expanded: false, pressed: false }, { checked: false, expanded: false, pressed: false }, "button checked=false pressed=false collapsed");
one("7.3", "open and pressed", "button", { expanded: true, pressed: true }, { expanded: true, pressed: true }, "button pressed=true expanded");
one("7.3", "a button that opens a menu", "button", { label: "Sort", expanded: false, has_popup: "menu" }, { label: "Sort", expanded: false, has_popup: "menu" }, 'button "Sort" collapsed has_popup=menu');
one("7.3", "a list that takes several", "listbox", { multiselectable: true }, { multiselectable: true }, "listbox multiselectable");
one("7.3", "a slider", "slider", { label: "Volume", num: 42, min: 0, max: 100, step: 0.5 }, { label: "Volume", num: 42, min: 0, max: 100, step: 0.5 }, 'slider "Volume" num=42');
one("7.3", "a vertical slider", "slider", { label: "Bass", orientation: "vertical", num: 3 }, { label: "Bass", orientation: "vertical", num: 3 }, 'slider "Bass" orientation=vertical num=3');
one("7.3", "a number without a range", "meter", { num: 0.25 }, { num: 0.25 }, "meter num=0.25");
one("7.3", "a cell counts from 0", "cell", { row: 0, col: 3 }, { row: 0, col: 3 }, "cell");
one("7.3", "a column without a row", "cell", { col: 0 }, { col: 0 }, "cell");
one("7.3", "a heading", "heading", { label: "Log", level: 2, lang: "sv" }, { label: "Log", level: 2, lang: "sv" }, 'heading "Log" level=2');
one("7.3", "an unknown size", "option", { pos: 3 }, { pos: 3 }, "option 3/?");
one("7.3", "a place in a set counts from 1", "option", { pos: 0, level: 0 }, {}, "option");
one("7.3", "empty text isn't sent", "group", { label: "", description: "", placeholder: "", lang: "" }, {}, "group");
one("7.4", "a live region", "group", { live: "polite" }, { live: "polite" }, "group");
one("7.5", "bounds", "button", { bounds: [2, 0, 10, 1] }, { bounds: [2, 0, 10, 1] }, "button");
one("7.5", "a region with a cursor", "group", {}, {}, "group", { region: { rows: 4, cursor: 0 } });
one("7.5", "a region that ends at the cursor", "group", {}, {}, "group", { region: { rows: 4 } });
one("8.6", "a cursor outside the region", "group", {}, {}, "group", { region: { rows: 4, cursor: 9 } });
trees.at(-1).update.region = { rows: 4 };
one("8.6", "a region without rows", "group", {}, {}, "group", { region: { rows: 0 } });
trees.at(-1).update.region = null;
one("11.3", "a tree that adds to the text", "group", {}, {}, "group", { presentation: "supplement" });
sends(
  "7.10",
  "relationships",
  { root: element("group", {}, [element("combobox", { key: "q", value: "x", selection: { anchor: 1, focus: 1 }, labelled_by: ["c", "gone"], described_by: ["c"], controls: ["l"], active_descendant: "o" }), element("listbox", { key: "l" }, [element("option", { key: "o" })]), element("text", { key: "c", label: "Find" })]), focus: "q" },
  [{ role: "group", children: [2, 3, 5] }, { role: "combobox", value: "x", selection: { anchor: 1, focus: 1 }, labelled_by: [5], described_by: [5], controls: [3], active_descendant: 4 }, { role: "listbox", children: [4] }, { role: "option" }, { role: "text", label: "Find" }],
  'group\n  combobox value="x" caret=1 *\n  listbox\n    option\n  text "Find"',
  { focus: 2 },
);
one("7.3", "an empty text field", "textbox", { value: "", placeholder: "Name", description: "Required" }, { value: "", placeholder: "Name", description: "Required" }, 'textbox value="" placeholder="Name" (Required)');
one("7.8", "a selection past the end of the value", "textbox", { value: "👋é", selection: { anchor: 0, focus: 9 } }, { value: "👋é", selection: { anchor: 0, focus: 2 } }, 'textbox value="👋é" caret=2');
one("12.3", "a secret", "textbox", { label: "Key", value: "hunter2", selection: { anchor: 7, focus: 7 }, secret: true }, { label: "Key", secret: true }, 'textbox "Key" value="" secret');
one("9.2", "custom actions", "option", { actions: ["click"], custom_actions: [{ id: 0, label: "Zero" }, { id: 3, label: "Stage" }] }, { actions: ["click"], custom_actions: [{ id: 3, label: "Stage" }] }, "option [click, Stage]");
one("9.1", "custom isn't listed with the standard actions", "option", { actions: ["custom", "click"] }, { actions: ["click"] }, "option [click]");
one("13", "17 custom actions", "option", { custom_actions: Array.from({ length: 17 }, (_, i) => ({ id: i + 1, label: "a" })) }, { custom_actions: Array.from({ length: 16 }, (_, i) => ({ id: i + 1, label: "a" })) }, `option [${Array(16).fill("a").join(", ")}]`);
one("12.1", "control characters", "textbox", { label: "a\x1b[31m\nb\x9b", value: "a\n\tb" }, { label: "a [31m b ", value: "a  b" }, 'textbox "a [31m b " value="a  b"');
one("12.1", "lines", "textbox", { value: "a\n\tb\r", multiline: true }, { value: "a\n\tb ", multiline: true }, 'textbox value="a\\n\\tb "');
one("12.1", "lines of code", "code", { value: "a\nb" }, { value: "a\nb" }, 'code value="a\\nb"');
one("13", "text of 1024 bytes", "text", { label: "a".repeat(1024) }, { label: "a".repeat(1024) }, `text "${"a".repeat(1024)}"`);
one("13", "text over 1024 bytes", "text", { label: "é".repeat(513) }, { label: `${"é".repeat(510)}…` }, `text "${"é".repeat(510)}…"`);

write("trees.json", trees);
