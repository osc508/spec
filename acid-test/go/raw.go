package main

import (
	"encoding/base64"
	"encoding/json"
	"fmt"
	"regexp"
	"strconv"
	"strings"
)

// The protocol without the library, for the cases that break its rules.

// toJSON is json.Marshal without the escapes meant for HTML.
func toJSON(v any) []byte {
	var b strings.Builder
	e := json.NewEncoder(&b)
	e.SetEscapeHTML(false)
	if err := e.Encode(v); err != nil {
		panic(err)
	}
	return []byte(strings.TrimSuffix(b.String(), "\n"))
}

// encode makes one message, as a list of sequences.
func encode(kind string, payload any, full bool, room, group int, key string) []string {
	text := base64.RawStdEncoding.EncodeToString(toJSON(payload))
	head := "\x1b]508;t=" + kind
	if full {
		head += ":f=1"
	}
	if len(text) <= room {
		return []string{head + key + ";" + text + "\x1b\\"}
	}
	var out []string
	for i := 0; len(text) > 0; i++ {
		part := text[:min(room, len(text))]
		text = text[len(part):]
		more := ""
		if len(text) > 0 {
			more = ":m=1"
		}
		out = append(out, fmt.Sprintf("%s:i=%d:n=%d%s%s;%s\x1b\\", head, group, i, more, key, part))
	}
	return out
}

var actionNames = []string{"", "click", "focus", "expand", "collapse", "increment", "decrement", "scroll_into_view",
	"scroll_up", "scroll_down", "show_context_menu", "dismiss", "custom"}

var (
	input = regexp.MustCompile(`^(?:\x1b\[\?508;([\d;]*)y` +
		`|\x1b\]508;t=action:node=(\d+):do=(\w+);([A-Za-z0-9+/=]*)(?:\x1b\\|\x07)` +
		`|(\x1b\[\?[\d;]*(?:\$y|c))` +
		`|(\x1b\[[\d;]*[A-Za-z~]|\x1bO[A-Z]|[^\x1b]))`)
	unfinished = regexp.MustCompile(`^\x1b(?:\[[\d;?$]*|O|\](?:[^\x07\x1b]|\x1b[^\\])*\x1b?)?$`)
	arrow      = regexp.MustCompile(`^\x1bO([ABCD])$`)
)

type (
	keyPress string
	// capabilities have the most bytes in a sequence, and the session's key as
	// a sequence repeats it, or "" if the terminal gives none.
	capabilities struct {
		chunk int
		key   string
	}
	demand struct {
		Reason int `json:"reason"`
	}
	// noted is an action, with its id and any data.
	noted map[string]any
)

// parse finds the messages in the input, and returns what isn't finished yet.
func parse(text string) (messages []any, rest string) {
	for text != "" {
		m := input.FindStringSubmatch(text)
		if m == nil {
			if unfinished.MatchString(text) {
				break
			}
			text = text[1:]
			continue
		}
		text = text[len(m[0]):]
		switch {
		case m[1] != "":
			var p []int
			for _, s := range strings.Split(m[1], ";") {
				n, _ := strconv.Atoi(s)
				p = append(p, n)
			}
			switch {
			case p[0] == 1 && len(p) >= 6:
				c := capabilities{chunk: p[2] * 1024}
				if len(p) >= 9 && min(p[6], p[7], p[8]) > 0 && max(p[6], p[7], p[8]) < 1<<16 {
					c.key = fmt.Sprintf(":k=%d.%d.%d", p[6], p[7], p[8])
				}
				messages = append(messages, c)
			case p[0] == 2:
				p = append(p, 0)
				messages = append(messages, demand{p[1]})
			case p[0] == 4 && len(p) >= 4:
				a := noted{"node": p[1]*65536 + p[2], "do": strconv.Itoa(p[3])}
				if p[3] > 0 && p[3] < len(actionNames) {
					a["do"] = actionNames[p[3]]
				}
				if len(p) > 4 {
					a["id"] = p[4]
				}
				messages = append(messages, a)
			}
		case m[3] != "":
			a := noted{}
			data, _ := base64.RawStdEncoding.DecodeString(strings.TrimRight(m[4], "="))
			_ = json.Unmarshal(data, &a)
			a["node"], _ = strconv.Atoi(m[2])
			a["do"] = m[3]
			messages = append(messages, a)
		case m[6] != "":
			messages = append(messages, keyPress(arrow.ReplaceAllString(m[6], "\x1b[$1")))
		}
	}
	return messages, text
}

// commands are the keys that do the same in every case.
var commands = map[keyPress]string{
	"\x0e": "next", "\x1bOQ": "next", "\x1b[12~": "next",
	"\x10": "previous", "\x1bOR": "previous", "\x1b[13~": "previous",
	"\x12": "again", "\x1b[15~": "again",
	"\x05": "expected", "\x1bOS": "expected", "\x1b[14~": "expected",
	"\x07": "list", "\x1b[17~": "list",
	"\x03": "quit", "\x1b[21~": "quit",
}
