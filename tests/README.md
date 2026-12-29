# Shared test examples

Messages with the correct result written next to each, so that every implementation of OSC 508 reads the spec the same way. Each file is a JSON array. Every example has a `name`, which is unique in its file, and the `section` of the spec it comes from.

If an example and the spec disagree, the spec is right, and the example has a bug.

To change the examples, edit `build.mjs`, run `node tests/build.mjs`, and commit the JSON files too.

## updates.json: for terminals and multiplexers

Decoded update payloads (§8).

| Field | Meaning |
| --- | --- |
| `before` | Payloads to apply first, all valid. Absent means there is no tree yet. |
| `update` | The payload to test, as JSON text. Parse it exactly as written, because some examples depend on how a number is written or on a repeated name. |
| `result` | `applied`; `rejected` (§8.4); or `incomplete`, for a payload that doesn't decode (§3.3). |
| `expect` | What the tree has afterwards. Only what matters to the example is listed. |

In `expect`, `null` means the tree doesn't have that field. Nodes are listed by id, and a `null` node isn't in the tree. For a boolean, `null` and `false` are the same, and for a list `null` and `[]` are. A `region` always has its `cursor` filled in.

## messages.json: for terminals and multiplexers

What a program writes, as raw bytes (§3). Before each example, start a session with mode 2508, the session key `12345.54321.33333` and a consumer attached.

Each entry in `writes` has the `bytes` of one write, and how many milliseconds pass before it (`after`). `expect` has the `seq` of the tree at the end, or `null` if there is none, and the announcements made.

## replies.json: for libraries

What a terminal sends, as raw bytes (§5, §9.3). Each string in `reads` is one read from the terminal. `expect` lists the messages the library should find, in order. Sizes in capabilities are in bytes, and they have a `key` only if the program has to send one.

An example with `node` is about an action on a node with those fields. In the others, treat every node as one that lists the action.

## trees.json: for libraries

A program's trees, and what the library sends for them (§7, §8). The names used for the protocol's fields are the protocol's own, so translate them to the library's.

| Field | Meaning |
| --- | --- |
| `tree` | The tree the program publishes. Elements hold their `children`, and `labelled_by`, `described_by`, `controls`, `active_descendant` and `focus` hold keys, not ids. |
| `update` | The payload to send, as the first message of the session, from a program called `t`. Ids are handed out from 1 in reading order. |
| `format` | The tree written out for tests (§11.5), one element to a line. |
| `then` | A second tree to publish after the first. Not every example has one. |
| `change` | The incremental payload to send for `then`, or `null` to send nothing. |

Compare payloads as JSON values, with 42 and 42.0 as the same number. The order of fields doesn't matter, but a field that isn't listed mustn't be sent.

## What isn't covered

Detection, how long to wait before sending `demand` again, bounds on screen, and what a screen reader says. The [acid test](../acid-test) is for the last two.

## Licence

MIT, like the examples in the spec.
