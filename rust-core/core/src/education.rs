//! Bounded evaluation policy, not a trained neuron or authenticated evidence.
//! Match functional PRE/POST cases; never use self-reported scores as evidence.
//! Inputs must be produced by a trusted assessment adapter (not yet wired).

use std::collections::{BTreeMap, BTreeSet};

#[derive(Clone, Copy, Debug)]
pub struct Measurement<'a> {
    pub run: &'a str,
    pub case: &'a str,
    pub score: u16, // 0..=10000 fixed-point
    pub measured_at: u64,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Decision {
    Insufficient,
    Invalid,
    ImprovedExperimental,
    Neutral,
    DegradedRollback,
    RegressionRollback,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Evaluation {
    pub decision: Decision,
    pub baseline: Option<u16>,
    pub post: Option<u16>,
    pub runs: usize,
    pub cases: usize,
}

fn result(decision: Decision, runs: usize, cases: usize) -> Evaluation {
    Evaluation {
        decision,
        baseline: None,
        post: None,
        runs,
        cases,
    }
}

fn valid(m: &Measurement<'_>) -> bool {
    !m.run.is_empty()
        && m.run.len() <= 128
        && !m.case.is_empty()
        && m.case.len() <= 128
        && m.score <= 10000
        && m.measured_at > 0
}

/// Distinct post runs, matched pre cases, case-balanced score, and regression
/// gate. No stable promotion. Duplicate run IDs are rejected conservatively.
pub fn evaluate(pre: &[Measurement<'_>], post: &[Measurement<'_>], lesson_at: u64) -> Evaluation {
    if lesson_at == 0 || pre.len() > 256 || post.len() > 256 {
        return result(Decision::Invalid, 0, 0);
    }
    let mut seen = BTreeSet::new();
    let mut baseline = BTreeMap::new();
    for m in pre {
        if !valid(m) || m.measured_at >= lesson_at || !seen.insert(m.run) {
            return result(Decision::Invalid, 0, 0);
        }
        if baseline.insert(m.case, m.score).is_some() {
            return result(Decision::Invalid, 0, 0);
        }
    }
    let mut matched: BTreeMap<&str, (u64, u64)> = BTreeMap::new();
    let mut runs = 0;
    for m in post {
        if !valid(m) || m.measured_at <= lesson_at || !seen.insert(m.run) {
            return result(Decision::Invalid, 0, 0);
        }
        if baseline.contains_key(m.case) {
            let entry = matched.entry(m.case).or_default();
            entry.0 += u64::from(m.score);
            entry.1 += 1;
            runs += 1;
        }
    }
    if runs < 5 || matched.len() < 3 {
        return result(Decision::Insufficient, runs, matched.len());
    }
    let mut before = 0.0;
    let mut after = 0.0;
    let mut regression = false;
    for (case, (sum, count)) in &matched {
        let b = f64::from(baseline[case]);
        let p = *sum as f64 / *count as f64;
        before += b;
        after += p;
        regression |= p < b;
    }
    let n = matched.len() as f64;
    let b = (before / n).round() as u16;
    let p = (after / n).round() as u16;
    let delta = i32::from(p) - i32::from(b);
    let decision = if delta <= -1000 {
        Decision::DegradedRollback
    } else if regression {
        Decision::RegressionRollback
    } else if delta >= 1000 {
        Decision::ImprovedExperimental
    } else {
        Decision::Neutral
    };
    Evaluation {
        decision,
        baseline: Some(b),
        post: Some(p),
        runs,
        cases: matched.len(),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn m<'a>(run: &'a str, case: &'a str, score: u16, t: u64) -> Measurement<'a> {
        Measurement {
            run,
            case,
            score,
            measured_at: t,
        }
    }

    #[test]
    fn requires_matched_independent_runs_and_no_regression() {
        let pre = [
            m("a", "x", 5000, 1),
            m("b", "y", 5000, 1),
            m("c", "z", 5000, 1),
        ];
        let mut post = [
            m("d", "x", 8000, 3),
            m("e", "y", 8000, 3),
            m("f", "z", 8000, 3),
            m("g", "x", 8000, 3),
            m("h", "y", 8000, 3),
        ];
        assert_eq!(
            evaluate(&pre, &post[..4], 2).decision,
            Decision::Insufficient
        );
        assert_eq!(
            evaluate(&pre, &post, 2).decision,
            Decision::ImprovedExperimental
        );
        post[2].score = 4000;
        assert_eq!(
            evaluate(&pre, &post, 2).decision,
            Decision::RegressionRollback
        );
        post[4].run = "d";
        assert_eq!(evaluate(&pre, &post, 2).decision, Decision::Invalid);
    }
}
