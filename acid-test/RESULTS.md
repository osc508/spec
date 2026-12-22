# Results without VoiceOver, 22 December 2026

macOS 26, 1,238 checks in each terminal with the Rust build. The Go and
TypeScript builds gave the same results in Ghostty, apart from the Go library's
bug below. Nothing here has been heard yet: it's
what the terminals show the accessibility API. Notifications were mostly not
checked, because the terminals only send them while they have the focus.

| | Ghostty 4fab29b12 | kitty c55ccef61 | zellij d8d0e301c in Ghostty |
| --- | --- | --- | --- |
| A control named only through `labelled_by` has a name (§7.7) | no | no | no |
| The text in a `terminal` node's cells can be read (§7.6) | no | no | no |
| A `document`'s caret is passed on (§7.9) | no | no | no |
| Bounds that start left of the region are cut off (§7.5) | no, mirrored | yes | yes |
| Bounds outside the screen give a usable frame (§7.5) | no, infinite | yes | yes |
| The pointer finds a node, with one without bounds beside it | no | yes | no |
| Turning on mode 2509 after the tree offers its actions (§9.3) | no, not until the next update | yes | yes |
| The screen's text is there without a tree, or with `supplement` (§11.3) | yes | no, kitty has no text for screen readers | yes |
| A tree 64 levels deep arrives whole (§13) | yes | yes | no, zellij cuts off the last 3 |
| A value can only be set where `set_value` is listed | no, it's offered and does nothing | the same | the same |

Lost in all of them: `busy`, `invalid`, `readonly`, `multiselectable`, `step`,
`lang`, `described_by`, the `scroll_into_view` action, and the `value` of a
`tab`.

In kitty, 50 changes to a live region in a second gave 50 announcements, and a
live region inside another was announced twice. That's from one run in which
kitty was in front.

Box ran twice but the results aren't reliable, see the README.

## The libraries

- **Go:** a `combobox` always gets a `value`, so one that only opens a menu
  becomes a text field (§7.10). The library sends an empty value for every field
  that has none, and `Element` has no way to say that there isn't one.

## Questions for the spec

- **Late actions (§9.3).** An action names a node and nothing else, so a
  program that reuses ids can't tell a click on the old item from one on the
  new. The `seq` of the tree the user was looking at would settle it.
- **`active` with an unchanged id (§7.10).** Terminals present the item "when
  `active` changes". In a list numbered by row the id stays the same while the
  item doesn't.
- **Focus on a hidden node (§7.3, §8.1).** Allowed, with nothing said about what
  the terminal should do.
- **Depth and multiplexers (§10.2, §13).** A program may use all 64 levels, a
  terminal need take no more, and a multiplexer adds some of its own.
- **`replace` for inline programs (§7.5, §11.3).** It hides the shell's output
  above the region as well.
