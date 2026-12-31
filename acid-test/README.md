# OSC 508 acid test

45 cases that send terminals accessibility trees built to go wrong in one
particular way, from every role with every field to a tree whose program has
crashed. It's for finding out what a screen reader user gets from
[OSC 508](https://osc508.github.io), which the
[shared examples](../tests) can't say: they stop at how a terminal reads an
update.

It lives with the spec so that a change to the spec and to the cases it affects
can be one commit.

There are three builds, on the [Rust](https://github.com/osc508/rust),
[Go](https://github.com/osc508/go) and
[TypeScript](https://github.com/osc508/typescript) libraries. They run the same
cases, so when a case goes wrong in one build and not the others, the library is
to blame, and when it goes wrong in all three, the terminal is.

## Build

Run everything below from this folder. You need Python 3, Rust, Go 1.24 or later, and Node 22.18 or later.

```bash
./build.sh
```

## Explore it with a screen reader

Run any one of these in a terminal that supports OSC 508:

```bash
rust/target/release/osc508-acid-test
```

```bash
go/acid-test
```

```bash
node typescript/src/main.ts
```

The list of cases is a tree too. Enter opens a case.

| Key | |
| --- | --- |
| Ctrl-N or F2 | Next step, then the next case |
| Ctrl-P or F3 | Previous case |
| Ctrl-R or F5 | Start the case again |
| Ctrl-E or F4 | Announce what this step should sound like |
| Ctrl-G or F6 | Back to the list |
| Ctrl-C or F10 | Quit |

Other keys go to the case. `--case ID` starts at a case, and `--list` prints
what each one is about.

Two things make a mistake easy to trace. Every line on the screen has the word
"wallpaper" in it and no node does, so hearing it while a tree replaces the
screen means cells are leaking. And each field has a word of its own, so what's
said tells you which field it came from.

## Cases that break the rules

Eight cases send what the libraries refuse to, such as a broken tree or a skipped
sequence number. All three builds send those without the library. `--raw` sends
every case that way, which shows what a terminal makes of a program that keeps
none of the rules the libraries do.

## Check a terminal, on macOS

```bash
python3 runner/run.py ghostty
```

This opens the terminal behind other windows, goes through every case and reads
the terminal's elements through the accessibility API. Use `kitty`, `zellij`
(in Ghostty) or `box` for the others, `--with go` or `--with typescript` for
another build, `--case ID` for one case, `-v` for every check and `--dump` for
the elements themselves. The app that runs it needs the Accessibility
permission. It looks for the terminals' OSC 508 branches in `~/osc508`, or in
the folder that `OSC508_ROOT` names.

A failed check is a `bug` when the spec is broken, and a `gap` when something
the program said is lost without a clear rule against it.

Box comes to the front for a moment when it starts, and it stopped updating
its elements while other windows covered it, so results from the background
aren't reliable there.

With `--voiceover` it also compares what VoiceOver says with what each step
should sound like. Turn on VoiceOver first, and "Allow VoiceOver to be
controlled with AppleScript" in VoiceOver Utility. This takes the focus and
presses real keys, but only while the terminal under test is in front. Allow about
seven minutes a terminal. It can't notice when VoiceOver says the same phrase
twice in a row.

## Check Windows Terminal with NVDA

Build the Go program with `GOOS=windows go build -o acid-test.exe .` in `go`, and
start NVDA with `--log-level=12 --log-file=nvda.log`. Then, on the Windows
desktop:

```bash
python runner/windows.py WindowsTerminal.exe acid-test.exe nvda.log out.json
```

This compares what NVDA says, from its log, with what each step should sound
like. Add case ids separated by commas to run only those. It presses real keys,
but only while the terminal under test is in front.

## Check the builds, on macOS and Linux

```bash
python3 runner/check.py
```

This runs all three in a fake terminal, and checks that the tree that arrives in
each step is the one the case says. The fake terminal comes from
[osc508/poc](https://github.com/osc508/poc), which has to be cloned next to this
repository.

## Change a case

The cases are in `cases/cases.py`, along with what a screen reader should make of
them. `python3 cases/build.py` turns them into `cases.json`, which the three
builds perform, and stops if a case names a section that the spec doesn't have.
What each operation in it does is in `cases/record.py`.

The builds use the libraries' published versions. When the spec changes ahead of
them, a case that needs the change can be marked `raw` until they catch up.

First results are in [RESULTS.md](RESULTS.md).
