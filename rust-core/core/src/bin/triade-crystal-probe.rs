use std::io::{self, BufRead};
use triade_core::crystal::{regulate, Risk, Urgency};

fn main() {
    for line in io::stdin().lock().lines() {
        let line = line.expect("fixture line");
        let mut fields = line.split_whitespace();
        let risk = match fields.next().unwrap() {
            "low" => Risk::Low,
            "medium" => Risk::Medium,
            "high" => Risk::High,
            "critical" => Risk::Critical,
            _ => panic!("invalid risk"),
        };
        let urgency = match fields.next().unwrap() {
            "low" => Urgency::Low,
            "medium" => Urgency::Medium,
            "high" => Urgency::High,
            _ => panic!("invalid urgency"),
        };
        let confidence = fields.next().unwrap().parse().unwrap();
        let pv7: Vec<f64> = fields.map(|v| v.parse().unwrap()).collect();
        let r = regulate(risk, urgency, confidence, &pv7).unwrap();
        println!(
            "{} {} {} {} {} {} {} {} {} {}",
            r.ethics,
            r.depth,
            r.creativity,
            r.relation,
            r.pv7_score,
            r.stability,
            r.intensity,
            r.q_crystal,
            r.s_rel,
            r.phi_memory
        );
    }
}
