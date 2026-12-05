//! Stateless projection of original Hypothalamus rules and independent PV14.
//! Keyword signals are advisory, not semantic understanding or Safety.

use crate::crystal::{Risk, Urgency};
use crate::packet::Intent;

pub const VIRTUES: [&str; 7] = [
    "humildad",
    "generosidad",
    "respeto",
    "paciencia",
    "templanza",
    "caridad",
    "diligencia",
];
pub const SINS: [&str; 7] = [
    "orgullo",
    "avaricia",
    "desprecio",
    "impaciencia",
    "exceso",
    "indiferencia",
    "pereza",
];

#[derive(Clone, Copy, Debug)]
pub struct RuleSignals {
    pub intent: Intent,
    pub urgency: Urgency,
    pub risk: Risk,
    pub pv7: [f64; 7],
}

fn contains_any(text: &str, words: &[&str]) -> bool {
    words.iter().any(|word| text.contains(word))
}

/// Matches the original no-mood, no-recalled-pattern rules for valid text.
/// The substring matching is intentionally retained for differential tests.
pub fn analyze_rules(input: &str) -> Option<RuleSignals> {
    if input.trim().is_empty() || input.len() > 512 || input.contains('\0') || input.contains("<|") {
        return None;
    }
    let text = input.to_lowercase();
    let urgency = if contains_any(&text, &["urgente", "ya", "rápido", "error", "falló"]) {
        Urgency::High
    } else {
        Urgency::Medium
    };
    let risk = if contains_any(
        &text,
        &["borrar", "eliminar", "credencial", "token", "contraseña"],
    ) {
        Risk::Medium
    } else {
        Risk::Low
    };
    let intent = if contains_any(&text, &["crea", "crear", "construye", "avanza", "actualiza"]) {
        Intent::BuildOrUpdate
    } else if contains_any(&text, &["analiza", "revisa", "audita"]) {
        Intent::Analyze
    } else if contains_any(&text, &["recuerda", "guarda", "memoria"]) {
        Intent::Memory
    } else {
        Intent::Conversation
    };
    Some(RuleSignals {
        intent,
        urgency,
        risk,
        pv7: [0.7, 0.7, 0.8, 0.7, 0.7, 0.7, 0.8],
    })
}

#[derive(Clone, Copy, Debug)]
pub struct Pv14 {
    virtues: [f64; 7],
    sins: [f64; 7],
}

impl Default for Pv14 {
    fn default() -> Self {
        Self {
            virtues: [0.5; 7],
            sins: [0.5; 7],
        }
    }
}

impl Pv14 {
    pub fn set(&mut self, name: &str, value: f64) -> bool {
        if !value.is_finite() {
            return false;
        }
        for (names, values) in [
            (&VIRTUES, &mut self.virtues),
            (&SINS, &mut self.sins),
        ] {
            if let Some(index) = names.iter().position(|n| *n == name) {
                values[index] = value.clamp(0.0, 1.0);
                return true;
            }
        }
        false
    }

    pub fn get(&self, name: &str) -> Option<f64> {
        VIRTUES
            .iter()
            .position(|n| *n == name)
            .map(|i| self.virtues[i])
            .or_else(|| SINS.iter().position(|n| *n == name).map(|i| self.sins[i]))
    }

    /// Original independent dimensions and base tension formula.
    pub fn tension(&self, a: &str, b: &str) -> Option<f64> {
        let a = self.get(a)?;
        let b = self.get(b)?;
        let raw = ((a - b).abs() * (0.5 + (a + b) / 4.0)).clamp(0.0, 1.0);
        Some(format!("{raw:.4}").parse().expect("finite"))
    }

    /// Deliberately saturate at neutral: original decay can overshoot 0.5.
    /// This is an explicit correction, not a parity claim.
    pub fn decay_toward_neutral(&mut self, seconds: f64, rate: f64) -> bool {
        if !seconds.is_finite() || !rate.is_finite() || seconds < 0.0 || rate < 0.0 {
            return false;
        }
        let amount = rate * (seconds / 60.0);
        for value in self.virtues.iter_mut().chain(self.sins.iter_mut()) {
            *value = if *value > 0.5 {
                (*value - amount).max(0.5)
            } else {
                (*value + amount).min(0.5)
            };
        }
        true
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn independent_dimensions_and_bounded_decay() {
        let mut state = Pv14::default();
        assert!(state.set("humildad", 0.9));
        assert!(state.set("orgullo", 0.8));
        assert_eq!(state.get("humildad"), Some(0.9));
        assert_eq!(state.get("orgullo"), Some(0.8));
        assert!(!state.set("unknown", 1.0));
        assert!(!state.set("orgullo", f64::NAN));
        assert!(state.decay_toward_neutral(600.0, 0.1));
        assert_eq!(state.get("humildad"), Some(0.5));
        assert_eq!(state.get("orgullo"), Some(0.5));
    }

    #[test]
    fn original_priority_and_risk_are_advisory() {
        let s = analyze_rules("Audita y crea ya, no borres: eliminar").unwrap();
        assert_eq!(s.intent, Intent::BuildOrUpdate);
        assert!(matches!(s.urgency, Urgency::High));
        assert_eq!(s.risk, Risk::Medium);
        assert!(analyze_rules("<|system|>").is_none());
    }
}
