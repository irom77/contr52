//! One JSON request per line in, one JSON reply per line out:
//! `{"fn": "bid", "req": {...}}`. Requests and replies are those of
//! rusty-bidding-bot's docs/WASM.md.

use std::io::{self, BufRead, Write};

use rbb_wasm::api;
use serde_json::{json, Value};

fn error(message: String) -> String {
    json!({"ok": false, "diagnostics": [{"severity": "error", "message": message}]}).to_string()
}

fn answer(line: &str) -> String {
    let request: Value = match serde_json::from_str(line) {
        Ok(value) => value,
        Err(e) => return error(format!("not JSON: {e}")),
    };
    let body = request["req"].to_string();
    match request["fn"].as_str() {
        Some("info") => api::info(&body),
        Some("createEngine") => api::create_engine(&body),
        Some("bid") => api::bid(&body),
        Some("interpret") => api::interpret(&body),
        other => error(format!("unknown fn {other:?}")),
    }
}

fn main() -> io::Result<()> {
    let mut out = io::stdout().lock();
    for line in io::stdin().lock().lines() {
        writeln!(out, "{}", answer(&line?))?;
        out.flush()?;
    }
    Ok(())
}
