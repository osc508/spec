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

OSC 508 is currently being refined through a series of proofs of concept. This process involves patching in OSC 508 support to well known existing programs and terminal emulators. Identifying [ecosystem obstacles](https://github.com/orgs/osc508/discussions/categories/ecosystem-obstacles) as well as [potential spec improvements](https://github.com/orgs/osc508/discussions/categories/potential-spec-improvements) is the primary purpose of this.

Another purpose is to help clarify the value proposition of OSC 508 for the developer community in general and for key stakeholders such as the maintainers of this software in particular. If the user impact of OSC 508 is unclear to you after reading the high-level overview above, the recordings of different screen readers at the links below will probably help to clarify things.

- [Lazygit](https://github.com/osc508/lazygit/pull/1)
- [Ghostty](https://github.com/osc508/ghostty/pull/1)
- [fzf](https://github.com/osc508/fzf/pull/1)
- [Atuin](https://github.com/osc508/atuin/pull/1)
- [Kitty](https://github.com/osc508/kitty/pull/1)
- [OpenCode](https://github.com/osc508/opencode/pull/1)
- [Zellij](https://github.com/osc508/zellij/pull/1)
- [Ink](https://github.com/osc508/ink/pull/1)
- [Nanocoder](https://github.com/osc508/nanocoder/pull/1)
- [wiki-cli](https://github.com/osc508/wiki-cli/pull/1)
- [GNOME Terminal](https://github.com/osc508/vte/pull/1)
- [Konsole](https://github.com/osc508/konsole/pull/1)
- [iTerm2](https://github.com/osc508/iTerm2/pull/1)
- [Windows Terminal](https://github.com/osc508/windows-terminal/pull/1)
- [Posting](https://github.com/osc508/posting/pull/1)
- [dialog](https://github.com/osc508/dialog/pull/1)
- [ncurses](https://github.com/osc508/ncurses/pull/1)
- [GhostWin](https://github.com/osc508/ghostwin/pull/1)

## Discussions

The OSC 508 organization has discussions enabled. Take a look at the [open discussions](https://github.com/orgs/osc508/discussions), and [create a new one](https://github.com/orgs/osc508/discussions/new/choose) if you have something new to bring up.

## Status

This is an early draft and a work in progress.

## Licence

- The text of the specification is licensed under [CC BY 4.0](LICENSE).
- The code, byte sequences and JSON samples in it, and the scripts in this repository, are licensed under [MIT](LICENSE-MIT).
- The patent commitment is the [Open Web Foundation Final Specification Agreement](OWFa-1.0.txt) (OWFa 1.0). It takes effect for a version once a copy naming that version is signed, and none has been signed yet.
