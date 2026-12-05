//! Laboratory-only projection adapter for differential tests.
use std::io::{self, BufRead};
use triade_core::task::{Execution, Receipt, State};

fn check(line: &str) -> Result<(), &'static str> {
    let mut fields = line.split_whitespace();
    let state =
        State::parse(fields.next().ok_or("invalid_input")?).ok_or("invalid_execution_status")?;
    let bits: Vec<bool> = fields
        .map(|field| match field {
            "0" => Ok(false),
            "1" => Ok(true),
            _ => Err("invalid_input"),
        })
        .collect::<Result<_, _>>()?;
    if bits.len() != 16 {
        return Err("invalid_input");
    }
    let result = Execution {
        status: state,
        executed: bits[0],
        effect_applied: bits[1],
        evidence_present: bits[2],
        observation_justified: bits[3],
        effect_expected: bits[4],
        artifact_required: bits[5],
        artifact_present: bits[6],
        postcondition_passed: bits[7],
        receipt: bits[8].then(|| Receipt {
            verified: bits[9],
            postcondition_passed: bits[10],
            evidence_present: bits[11],
            verifier_present: bits[12],
            rollback_required: bits[13],
            rollback_ref_present: bits[14],
            irreversible: bits[15],
        }),
    };
    result.validate()
}

fn main() -> io::Result<()> {
    for line in io::stdin().lock().lines() {
        let line = line?;
        println!(
            "{}",
            if check(&line).is_ok() {
                "accept"
            } else {
                "reject"
            }
        );
    }
    Ok(())
}
