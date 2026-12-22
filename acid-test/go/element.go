package main

import (
	"encoding/json"
	"strconv"

	"github.com/osc508/go"
)

// node is one as the cases have it, which may be wrong on purpose.
type node map[string]any

func (n node) id() int { return whole(n["id"]) }

func (n node) children() []int {
	list, _ := n["children"].([]any)
	var out []int
	for _, id := range list {
		out = append(out, whole(id))
	}
	return out
}

// with is a copy with some fields changed.
func (n node) with(fields node) node {
	out := node{}
	for k, v := range n {
		out[k] = v
	}
	for k, v := range fields {
		out[k] = v
	}
	return out
}

func whole(v any) int {
	switch v := v.(type) {
	case float64:
		return int(v)
	case int:
		return v
	}
	return 0
}

// into copies a field that the library reads from JSON the way the wire has it.
func (n node) into(field string, to any) {
	if v, ok := n[field]; ok {
		if err := json.Unmarshal(toJSON(v), to); err != nil {
			panic(err)
		}
	}
}

func (n node) keys(field string) []string {
	var ids []int
	n.into(field, &ids)
	var out []string
	for _, id := range ids {
		out = append(out, strconv.Itoa(id))
	}
	return out
}

// element is a node as the library takes it, with its id as its key.
func element(n node, children []*osc508.Element) *osc508.Element {
	e := &osc508.Element{
		Key: strconv.Itoa(n.id()), Children: children,
		LabelledBy: n.keys("labelled_by"), DescribedBy: n.keys("described_by"), Controls: n.keys("controls"),
	}
	if a, ok := n["active"]; ok {
		e.ActiveDescendant = strconv.Itoa(whole(a))
	}
	for field, to := range map[string]any{
		"role": &e.Role, "label": &e.Label, "value": &e.Value, "description": &e.Description, "placeholder": &e.Placeholder, "lang": &e.Lang,
		"actions": &e.Actions, "custom_actions": &e.CustomActions,
		"selected": &e.Selected, "checked": &e.Checked, "expanded": &e.Expanded, "pressed": &e.Pressed,
		"busy": &e.Busy, "disabled": &e.Disabled, "required": &e.Required, "invalid": &e.Invalid, "protected": &e.Protected,
		"multiline": &e.Multiline, "multiselectable": &e.Multiselectable, "readonly": &e.ReadOnly,
		"num": &e.Num, "min": &e.Min, "max": &e.Max, "step": &e.Step,
		"pos": &e.Pos, "size": &e.Size, "level": &e.Level, "rows": &e.Rows, "cols": &e.Cols, "row": &e.Row, "col": &e.Col,
		"live": &e.Live, "sel": &e.Selection, "bounds": &e.Bounds,
	} {
		n.into(field, to)
	}
	return e
}
