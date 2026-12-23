package main

import (
	"os"

	"golang.org/x/sys/windows"
)

// interpretEscapes makes the console pass on escape sequences, which it only
// does for programs that ask, and returns a function that puts it back.
func interpretEscapes() (func(), error) {
	out := windows.Handle(os.Stdout.Fd())
	var saved uint32
	if err := windows.GetConsoleMode(out, &saved); err != nil {
		return nil, err
	}
	mode := saved | windows.ENABLE_PROCESSED_OUTPUT | windows.ENABLE_VIRTUAL_TERMINAL_PROCESSING | windows.DISABLE_NEWLINE_AUTO_RETURN
	if err := windows.SetConsoleMode(out, mode); err != nil {
		return nil, err
	}
	return func() { _ = windows.SetConsoleMode(out, saved) }, nil
}
