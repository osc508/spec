# Results, 22 December 2026

> These results are a snapshot from 22 December 2026, and don't describe the
> terminals or the test as they are today. What differs from the current test:
>
> - The `rename` case was added later that day. The `hidden` case is gone, because
>   the spec no longer has that field.
> - The field called `active` here is now `active_descendant` in the spec.
> - The tables show the first results. "Fixed since", "settled since" and the
>   paragraphs about later fixes were added afterwards.

macOS 26 with VoiceOver, on the Rust build: Ghostty 4fab29b12, kitty c55ccef61,
Box 261fa81, and zellij d8d0e301c in Ghostty. Each terminal ran all 45 cases
once in front with VoiceOver on. Ghostty, kitty and zellij also ran in the
background, where the Go and TypeScript builds gave the same results in Ghostty
as the Rust one, apart from the Go library's bug below.

What VoiceOver says depends on timing, so a phrase that was missed once isn't
proof. A few Ghostty cases ran twice, and it's noted where the two differ.

## What works everywhere

Moving through a list, two items with the same name, typing, deleting and moving
the caret, passwords, live regions one at a time, items said while typing in a
filter keeps the focus (not in Box), French and Japanese text, and falling back
to the screen's text when a session ends (in kitty, only the text around the
cursor).

## What a VoiceOver user gets wrong or misses

| | Ghostty | kitty | Box | zellij in Ghostty |
| --- | --- | --- | --- | --- |
| Focus stays on row 3 while the list scrolls under it: the new item is said | no | no | no | no |
| The same in a filter list, where `active` keeps its id: the new item is said | no | no | no | no |
| A dialog's title is said when focus moves into it | no, fixed since | no, fixed since | no, fixed since | no, fixed since |
| Text that appears in a `terminal` node is said (§7.6) | no | no | no | no |
| An `active` that names a hidden node is ignored (§7.10) | no, it's said | no, it's said | no, it's said | no, it's said |
| A live region inside a hidden group stays quiet (§7.3) | no, it's said | no, it's said | yes | no, it's said |
| Focus and a live region change in one update: both are said | not always, the item was lost in one run of two | no, the result count was lost | yes | no, the item was lost |
| What's typed in a filter field is said | yes | yes | no, only the result count | yes |
| The focused item is said when a tree with live regions first appears | yes | yes | not in the filter list, only the result count | no, only the live region |
| The focused node is said with `supplement` (§11.3) | no, twice | yes | yes | yes |
| The last of 20 announcements at once is said | no, twice | yes | no | no |

Dialogs have since been fixed in Ghostty, kitty and Box, which also fixes zellij
in Ghostty. The title and the description now come after the focused button, in
full and once. For comparison, on the same Mac with the same text:

| | What VoiceOver said |
| --- | --- |
| The four terminals | Cancel button. Really, There is no way back |
| `role="alertdialog"` in Chrome | Cancel button Really There is no way back alert dialog |
| `role="alertdialog"` in Safari | Cancel button Really There is no way back web alert dialog |
| `confirm()` in Chrome | (address) says window, In (address) says description, Really There is no way back, group 4 items, OK button |
| `confirm()` in Safari, twice | Cancel button. The message only came when the dialog closed |

The terminals say "dialog" at the end too since then: "Cancel button", then
"Really, There is no way back, dialog".

The phrases in this file come from VoiceOver's last phrase, which also has what
was cut off after a few hundredths of a second. So something listed as said may
not have been heard. The dialog results were checked against the time between
phrases.

The two rows about hidden nodes have since been fixed in Ghostty, kitty and Box,
and §11.2 now says what focus on a hidden node does. With VoiceOver, nothing
hidden is said in any of the three.

The first two rows, where a name changes and the id doesn't, have been changed in
Ghostty, kitty and Box too: they announce the new name, as §11.2 now asks. The
`rename` case, a button that changes its label, was added for it. VoiceOver now
says the new name once and in full in all four terminals: "Play" for the button,
"dune" for the row, and "birch, 1 of 1" after the echo of the typed letter. Of
fifty labels in a second it says the first it catches and the last. It also said
every row while real key presses scrolled a list numbered by row in Ghostty, kitty
and Box.

Box said nothing when a node kept its id and got another role, such as a row that
becomes a button, and its element kept the old role. It now says "Elder button
(3 of 3)", like the others.

A live region that changed 50 times in a second made every terminal post 40 or
more announcements, each cutting off the one before. §12.7 says to limit them to
a few per second.

## What the terminals show the accessibility API

| | Ghostty | kitty | Box | zellij in Ghostty |
| --- | --- | --- | --- | --- |
| A control named only through `labelled_by` has a name (§7.7) | no | no | yes | no |
| The text in a `terminal` node's cells can be read (§7.6) | no | no | no | no |
| A `document`'s caret is passed on (§7.9) | no | no | yes | no |
| Bounds that start left of the region are cut off (§7.5) | no, mirrored | yes | yes | yes |
| Bounds outside the screen give a usable frame (§7.5) | no, infinite | yes | no, outside the window | yes |
| The pointer finds a node, with one without bounds beside it | no | yes | no, it finds no nodes | no |
| Turning on mode 2509 after the tree offers its actions (§9.3) | no, not until the next update | yes | yes | yes |
| The screen's text is there without a tree, or with `supplement` (§11.3) | yes | no, kitty only gives the text around the cursor | not after `clear` | yes |
| A tree 64 levels deep arrives whole (§13) | yes | yes | no, zellij cuts off the last 3 | no, zellij cuts off the last 3 |
| A value can only be set where `set_value` is listed | no, it's offered and does nothing | the same | the same | the same |

Lost in all of them: `busy`, `invalid`, `readonly`, `multiselectable`, `step`,
`lang`, `described_by`, and the `value` of a `tab`. All but Box lose the
`scroll_into_view` action. Box also loses `expanded`, `level`, `rows` and `cols`,
the `dismiss`, `show_context_menu`, scrolling and custom actions, and it sends
clicks for a disabled button.

## The libraries

- **Go:** an empty `combobox` that the user can type in looks like one that only
  opens a menu (§7.10), unless it has a `Selection` or offers `set_value`.
  `Element` can't tell an empty value from none. Until 0.1.2 it was the other way
  around: every `combobox` looked like a text field.

## Questions for the spec

- **Late actions (§9.3).** An action names a node and nothing else, so a
  program that reuses ids can't tell a click on the old item from one on the
  new. The `seq` of the tree the user was looking at would settle it.
- **An unchanged id with a new item (§7.2, §7.10).** Terminals present the item
  "when `active` changes", and nothing says what to do when the focused node
  itself becomes something else. In a list numbered by row both happen on every
  scroll, and all four terminals are silent. Settled since: terminals must
  present the change (§11.2), and programs should give items their own ids (§7.2).
- **Focus and a live region in one update (§7.4).** It happens in every filter
  list, and one of the two often gets lost. The spec could say which goes first.
- **Live regions that are there from the start (§7.4).** Whether they're news
  isn't said. Through zellij they're spoken, over the focused item.
- **Live regions inside each other (§7.4).** Three of the four post the same
  change twice, though VoiceOver says it once.
- **Depth and multiplexers (§10.2, §13).** A program may use all 64 levels, a
  terminal need take no more, and a multiplexer adds some of its own.
- **`replace` for inline programs (§7.5, §11.3).** It hides the shell's output
  above the region as well.
