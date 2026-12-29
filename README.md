# An accessibility tree for terminal programs

The specification is in [`osc508.md`](osc508.md), and you can also [read it as a web page](https://osc508.github.io/specification/).

OSC 508 is a draft escape sequence protocol that lets a terminal program describe its interface using semantics similar to ARIA alongside each frame it draws. OSC 508 support gives assistive technology such as screen readers access to a semantic tree representation of the UI instead of a grid of characters.

For example, a program with OSC 508 support that draws the following TUI:

```
┌─ Search commands ─────────────────────────┐
│                                           │
│  Search: [ cargo█                    ]    │
│                                           │
│  ┌─ Results (2) ───────────────────────┐  │
│  │                                     │  │
│  │    cargo build                      │  │
│  │  ❯ cargo test              ◀        │  │
│  │                                     │  │
│  └─────────────────────────────────────┘  │
│                                           │
└───────────────────────────────────────────┘
```

would also send this, encoded as JSON:

```
combobox "Search", value "cargo", active option "cargo test"
listbox "Results"
  option "cargo build"
  option "cargo test", selected
```

A terminal emulator with OSC 508 support in turn makes that accessibility tree available to assistive technologies and forwards actions, such as clicks, back to the program.

## Proof of concept

OSC 508 is currently being refined through a series of proofs of concept, which patch OSC 508 support into well known existing programs and terminal emulators. The website has [the list of them](https://osc508.github.io/#proof-of-concept), and most have recordings of different screen readers using them.

## Discussions

Questions and ideas are welcome in the [discussions](https://github.com/orgs/osc508/discussions).

## Status

This is an early draft and a work in progress.

## Licence

- The text of the specification is licensed under [CC BY 4.0](LICENSE).
- The code, byte sequences and JSON samples in it, and the scripts in this repository, are licensed under [MIT](LICENSE-MIT).
- The patent commitment is the [Open Web Foundation Final Specification Agreement](OWFa-1.0.txt) (OWFa 1.0). It takes effect for a version once a copy naming that version is signed, and none has been signed yet.
