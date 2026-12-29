//! Between the cases' JSON and the library's types.

use osc508::{Action, ActionKind, Bounds, Checked, CustomAction, Element, Live, Presentation, Region, Role, Selection};
use serde_json::{Value, json};

#[rustfmt::skip]
const ROLES: [Role; 57] = [
    Role::Generic, Role::Group, Role::Region, Role::Heading, Role::Paragraph, Role::Text, Role::Separator,
    Role::Toolbar, Role::Document, Role::Log, Role::Status, Role::Alert, Role::Timer, Role::Figure, Role::Image,
    Role::Note, Role::Code, Role::Terminal, Role::Button, Role::Link, Role::Checkbox, Role::Radio, Role::RadioGroup,
    Role::Switch, Role::Textbox, Role::Searchbox, Role::Combobox, Role::Slider, Role::SpinButton, Role::ProgressBar,
    Role::Meter, Role::Scrollbar, Role::List, Role::ListItem, Role::Listbox, Role::Option, Role::Menu, Role::MenuBar,
    Role::MenuItem, Role::MenuItemCheckbox, Role::MenuItemRadio, Role::TabList, Role::Tab, Role::TabPanel, Role::Tree,
    Role::TreeItem, Role::Table, Role::Grid, Role::Row, Role::RowGroup, Role::Cell, Role::GridCell,
    Role::ColumnHeader, Role::RowHeader, Role::Dialog, Role::AlertDialog, Role::Tooltip,
];

fn role(name: &Value) -> Role {
    let found = ROLES.into_iter().find(|role| json!(role) == *name);
    found.unwrap_or_else(|| panic!("no role {name}"))
}

/// Ids as keys.
fn keys(ids: &Value) -> Vec<String> {
    ids.as_array().into_iter().flatten().map(Value::to_string).collect()
}

/// A node as the library takes it, with its id as its key.
#[allow(clippy::cast_possible_truncation)]
pub fn element(node: &Value, children: Vec<Element>) -> Element {
    let text = |field: &str| node[field].as_str().map(String::from);
    let flag = |field: &str| node[field] == json!(true);
    let count = |field: &str| node[field].as_u64().map(|n| n as usize);
    let small = |value: &Value| value.as_u64().unwrap_or(0) as u16;
    Element {
        children,
        label: text("label"),
        value: text("value"),
        description: text("description"),
        placeholder: text("placeholder"),
        lang: text("lang"),
        actions: serde_json::from_value(node["actions"].clone()).unwrap_or_default(),
        custom_actions: node["custom_actions"]
            .as_array()
            .into_iter()
            .flatten()
            .map(|a| CustomAction { id: small(&a["id"]), label: a["label"].as_str().unwrap_or_default().into() })
            .collect(),
        selected: node["selected"].as_bool(),
        checked: match &node["checked"] {
            Value::Bool(true) => Some(Checked::True),
            Value::Bool(false) => Some(Checked::False),
            Value::String(_) => Some(Checked::Mixed),
            _ => None,
        },
        pressed: node["pressed"].as_bool(),
        expanded: node["expanded"].as_bool(),
        busy: flag("busy"),
        disabled: flag("disabled"),
        required: flag("required"),
        invalid: flag("invalid"),
        secret: flag("protected"),
        multiline: flag("multiline"),
        multiselectable: flag("multiselectable"),
        readonly: flag("readonly"),
        num: node["num"].as_f64(),
        min: node["min"].as_f64(),
        max: node["max"].as_f64(),
        step: node["step"].as_f64(),
        pos: count("pos"),
        size: count("size"),
        level: count("level"),
        rows: count("rows"),
        cols: count("cols"),
        row: count("row"),
        col: count("col"),
        live: node["live"].as_str().map(|live| match live {
            "off" => Live::Off,
            "assertive" => Live::Assertive,
            _ => Live::Polite,
        }),
        bounds: node["bounds"].as_array().map(|b| Bounds {
            col: small(&b[0]),
            row: small(&b[1]),
            cols: small(&b[2]),
            rows: small(&b[3]),
        }),
        selection: serde_json::from_value::<Selection>(node["sel"].clone()).ok(),
        labelled_by: keys(&node["labelled_by"]),
        described_by: keys(&node["described_by"]),
        controls: keys(&node["controls"]),
        active_descendant: node.get("active").map(Value::to_string),
        ..Element::new(role(&node["role"]), node["id"].to_string())
    }
}

#[allow(clippy::cast_possible_truncation)]
pub fn region(value: &Value) -> Option<Region> {
    Some(Region { rows: value["rows"].as_u64()? as u16, cursor: value["cursor"].as_u64().map(|row| row as u16) })
}

pub fn presentation(value: &Value) -> Presentation {
    if value == "supplement" { Presentation::Supplement } else { Presentation::Replace }
}

fn name(kind: &ActionKind) -> &'static str {
    match kind {
        ActionKind::Click => "click",
        ActionKind::Focus => "focus",
        ActionKind::Expand => "expand",
        ActionKind::Collapse => "collapse",
        ActionKind::Increment => "increment",
        ActionKind::Decrement => "decrement",
        ActionKind::ScrollIntoView => "scroll_into_view",
        ActionKind::ScrollUp => "scroll_up",
        ActionKind::ScrollDown => "scroll_down",
        ActionKind::ShowContextMenu => "show_context_menu",
        ActionKind::Dismiss => "dismiss",
        ActionKind::SetValue(_) | ActionKind::SetNumber(_) => "set_value",
        ActionKind::SetSelection(_) => "set_selection",
        ActionKind::Custom(_) => "custom",
        _ => "unknown",
    }
}

/// An action as the raw parser gives it.
pub fn noted(action: &Action) -> Value {
    let mut out = json!({ "node": action.key.parse::<u64>().unwrap_or(0), "do": name(&action.kind) });
    match &action.kind {
        ActionKind::Custom(id) => out["id"] = json!(id),
        ActionKind::SetSelection(selection) => {
            out["anchor"] = json!(selection.anchor);
            out["focus"] = json!(selection.focus);
        }
        ActionKind::SetValue(value) => out["value"] = json!(value),
        ActionKind::SetNumber(number) => out["num"] = json!(number),
        _ => {}
    }
    out
}
