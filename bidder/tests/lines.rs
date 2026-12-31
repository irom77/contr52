use std::io::{BufRead, BufReader, Write};
use std::process::{Command, Stdio};

use serde_json::{json, Value};

#[test]
fn answers_line_by_line_and_survives_bad_lines() {
    let mut child = Command::new(env!("CARGO_BIN_EXE_contr52-bidder"))
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .spawn()
        .unwrap();
    let mut input = child.stdin.take().unwrap();
    let mut output = BufReader::new(child.stdout.take().unwrap());
    let mut ask = |line: String| -> Value {
        writeln!(input, "{line}").unwrap();
        let mut reply = String::new();
        output.read_line(&mut reply).unwrap();
        serde_json::from_str(&reply).unwrap()
    };
    let cards = json!({"cards": {"ns": "Brill-GIB-BBO", "tuning": "brill"}});
    let engine = ask(json!({"fn": "createEngine", "req": cards}).to_string())["engine"].clone();
    assert!(engine.is_number());
    let bid = json!({"fn": "bid", "req": {"engine": engine, "hand": "KJT73.76.A54.Q98", "dealer": "N",
                     "vul": "NS", "auction": "1NT Pass"}})
    .to_string();
    assert_eq!(ask(bid.clone())["call"], "2H");
    assert_eq!(ask("not json".into())["ok"], false);
    assert_eq!(ask(json!({"fn": "nonsense", "req": {}}).to_string())["ok"], false);
    assert_eq!(ask(bid)["call"], "2H");
    drop(input);
    assert!(child.wait().unwrap().success());
}
