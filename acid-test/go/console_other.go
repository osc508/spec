//go:build !windows

package main

// interpretEscapes does nothing: only Windows has to be asked.
func interpretEscapes() (func(), error) { return func() {}, nil }
