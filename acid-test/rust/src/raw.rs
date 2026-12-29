//! The protocol without the library, for the cases that break its rules.

use base64::{Engine as _, engine::general_purpose::STANDARD_NO_PAD};
use regex::bytes::Regex;
use serde_json::{Value, json};
use std::sync::LazyLock;

/// One message, as a list of sequences.
pub fn encode(kind: &str, payload: &Value, full: bool, room: usize, group: u64, key: &str) -> Vec<String> {
    let text = STANDARD_NO_PAD.encode(payload.to_string());
    let head = format!("\x1b]508;t={kind}{}", if full { ":f=1" } else { "" });
    if text.len() <= room {
        return vec![format!("{head}{key};{text}\x1b\\")];
    }
    let parts = text.len().div_ceil(room);
    (0..parts)
        .map(|i| {
            let part = &text[i * room..text.len().min((i + 1) * room)];
            let more = if i + 1 < parts { ":m=1" } else { "" };
            format!("{head}:i={group}:n={i}{more}{key};{part}\x1b\\")
        })
        .collect()
}

const ACTIONS: [&str; 13] = [
    "",
    "click",
    "focus",
    "expand",
    "collapse",
    "increment",
    "decrement",
    "scroll_into_view",
    "scroll_up",
    "scroll_down",
    "show_context_menu",
    "dismiss",
    "custom",
];

static INPUT: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(concat!(
        r"^(?:\x1b\[\?508;([0-9;]*)y",
        r"|\x1b\]508;t=action:node=([0-9]+):do=([a-z_]+);([A-Za-z0-9+/=]*)(?:\x1b\\|\x07)",
        r"|(\x1b\[\?[0-9;]*(?:\$y|c))",
        r"|(\x1b\[[0-9;]*[A-Za-z~]|\x1bO[A-Z]|[^\x1b]))",
    ))
    .expect("a valid pattern")
});
static UNFINISHED: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(r"^\x1b(?:\[[0-9;?$]*|O|\](?:[^\x07\x1b]|\x1b[^\\])*\x1b?)?$").expect("a valid pattern")
});

pub enum Message {
    Key(String),
    /// The most bytes in a sequence, and the session's key as a sequence
    /// repeats it, which is empty if the terminal gives none.
    Capabilities(usize, String),
    /// A demand, with its reason.
    Demand(u64),
    /// An action, with its node and any data.
    Action(Value),
}

/// Takes the messages out of the input, and leaves what isn't finished yet.
pub fn parse(input: &mut Vec<u8>) -> Vec<Message> {
    let mut messages = Vec::new();
    let mut at = 0;
    while at < input.len() {
        let rest = &input[at..];
        let Some(found) = INPUT.captures(rest) else {
            // A character can also be cut in half.
            let cut = std::str::from_utf8(rest).is_err_and(|e| e.valid_up_to() == 0 && e.error_len().is_none());
            if UNFINISHED.is_match(rest) || cut {
                break;
            }
            at += 1;
            continue;
        };
        at += found[0].len();
        let text = |i: usize| found.get(i).map(|m| String::from_utf8_lossy(m.as_bytes()).into_owned());
        if let Some(csi) = text(1) {
            let p: Vec<u64> = csi.split(';').map(|n| n.parse().unwrap_or(0)).collect();
            match p[..] {
                [1, _, kib, _, _, _, ref key @ ..] => {
                    let key = match key {
                        &[a, b, c, ..] if [a, b, c].iter().all(|n| (1..1 << 16).contains(n)) => {
                            format!(":k={a}.{b}.{c}")
                        }
                        _ => String::new(),
                    };
                    messages.push(Message::Capabilities(usize::try_from(kib).unwrap_or(4) * 1024, key));
                }
                [2, ..] => messages.push(Message::Demand(p.get(1).copied().unwrap_or(0))),
                [4, high, low, action, ..] => {
                    let name = usize::try_from(action).ok().and_then(|i| ACTIONS.get(i));
                    let mut noted = json!({ "node": high * 65536 + low, "do": name });
                    if let Some(id) = p.get(4) {
                        noted["id"] = json!(id);
                    }
                    messages.push(Message::Action(noted));
                }
                _ => {}
            }
        } else if let (Some(node), Some(name), Some(data)) = (text(2), text(3), text(4)) {
            let data = STANDARD_NO_PAD.decode(data.trim_end_matches('=')).unwrap_or_default();
            let mut noted: Value = serde_json::from_slice(&data).unwrap_or_else(|_| json!({}));
            noted["node"] = json!(node.parse::<u64>().unwrap_or(0));
            noted["do"] = json!(name);
            messages.push(Message::Action(noted));
        } else if let Some(key) = text(6) {
            let arrow = key.strip_prefix("\x1bO").filter(|k| "ABCD".contains(k));
            messages.push(Message::Key(arrow.map_or(key.clone(), |k| format!("\x1b[{k}"))));
        }
    }
    input.drain(..at);
    messages
}

/// What a key does in every case, if it does.
pub fn command(key: &str) -> &'static str {
    match key {
        "\x0e" | "\x1bOQ" | "\x1b[12~" => "next",
        "\x10" | "\x1bOR" | "\x1b[13~" => "previous",
        "\x12" | "\x1b[15~" => "again",
        "\x05" | "\x1bOS" | "\x1b[14~" => "expected",
        "\x07" | "\x1b[17~" => "list",
        "\x03" | "\x1b[21~" => "quit",
        _ => "",
    }
}
