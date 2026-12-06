use std::io::{self, BufRead};
use triade_core::hypothalamus::analyze_rules;

fn main() {
    for line in io::stdin().lock().lines() {
        let line = line.expect("fixture");
        let s = analyze_rules(&line).expect("valid fixture");
        println!("{:?} {:?} {:?} {:?}", s.intent, s.urgency, s.risk, s.pv7);
    }
}
