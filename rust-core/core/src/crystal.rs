//! Numeric projection of original Crystal v2 1.8F, plus a bounded
//! conversational policy adapter. Scores are not permissions or evidence.

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Risk {
    Low,
    Medium,
    High,
    Critical,
}

#[derive(Clone, Copy, Debug)]
pub enum Urgency {
    Low,
    Medium,
    High,
}

#[derive(Clone, Copy, Debug)]
pub struct Reading {
    pub ethics: f64,
    pub depth: f64,
    pub creativity: f64,
    pub relation: f64,
    pub pv7_score: f64,
    pub stability: f64,
    pub intensity: f64,
    pub q_crystal: f64,
    pub s_rel: f64,
    pub phi_memory: f64,
}

fn clamp(x: f64) -> f64 {
    x.clamp(0.0, 1.0)
}

fn round(x: f64, digits: usize) -> f64 {
    // Decimal rounding of the finite binary float, matching Python round.
    format!("{x:.digits$}").parse().expect("finite decimal")
}

pub fn regulate(risk: Risk, urgency: Urgency, confidence: f64, pv7: &[f64]) -> Option<Reading> {
    if !confidence.is_finite()
        || !(0.0..=1.0).contains(&confidence)
        || pv7.len() > 32
        || pv7.iter().any(|v| !v.is_finite())
    {
        return None;
    }
    let p = if pv7.is_empty() {
        0.5
    } else {
        round(
            pv7.iter().map(|v| clamp(*v)).sum::<f64>() / pv7.len() as f64,
            2,
        )
    };
    let u = match urgency {
        Urgency::Low => 0.25,
        Urgency::Medium => 0.55,
        Urgency::High => 0.85,
    };
    let (r, penalty, pressure) = match risk {
        Risk::Low => (0.20, 0.0, 0.10),
        Risk::Medium => (0.45, 0.12, 0.35),
        Risk::High => (0.75, 0.30, 0.70),
        Risk::Critical => (1.0, 0.45, 1.0),
    };
    let intensity = round((u + r) / 2.0, 2);
    let stability = round(clamp(0.45 + confidence * 0.30 + p * 0.25 - penalty), 2);
    let mut ethics = clamp(0.72 + p * 0.22);
    let mut depth = clamp(0.50 + confidence * 0.25 + stability * 0.10);
    let mut creativity = clamp(0.45 + p * 0.12 - intensity * 0.10);
    let relation = clamp(0.55 + p * 0.20 + confidence * 0.10);
    if matches!(risk, Risk::High | Risk::Critical) {
        ethics = ethics.max(0.95);
        creativity = creativity.min(0.35);
    }
    if confidence < 0.4 {
        depth = depth.min(0.55);
    }
    let s_h = clamp(p * 0.48 + (1.0 - intensity) * 0.30 + (1.0 - pressure) * 0.22);
    let s_t = clamp(
        ethics * 0.28 + depth * 0.24 + relation * 0.20 + stability * 0.18 + creativity * 0.10,
    );
    let alpha = clamp(0.55 + p * 0.10 - pressure * 0.10);
    let beta = clamp(1.0 - alpha);
    let s_rel = clamp(alpha * s_h + beta * s_t);
    let c_prime = clamp(creativity * 0.22 + depth * 0.08);
    let i_prime = 1.0 + intensity * 0.55 + pressure * 0.35;
    let r_prime = 1.0 + stability * 0.45 + ethics * 0.10;
    let phi_memory = clamp(0.62 + confidence * 0.38);
    let q = clamp(clamp((s_rel + c_prime) / i_prime).powf(r_prime) * phi_memory);
    Some(Reading {
        ethics: round(ethics, 2),
        depth: round(depth, 2),
        creativity: round(creativity, 2),
        relation: round(relation, 2),
        pv7_score: p,
        stability,
        intensity,
        q_crystal: round(q, 3),
        s_rel: round(s_rel, 3),
        phi_memory: round(phi_memory, 3),
    })
}

/// New conservative adapter, NOT an original Crystal formula or Safety.
/// The caller's independent risk verdict is authoritative; never reduced.
pub fn conversational_limit(risk: Risk, confidence: f64, requested: u32) -> Option<u32> {
    if !confidence.is_finite()
        || !(0.0..=1.0).contains(&confidence)
        || !(1..=96).contains(&requested)
        || matches!(risk, Risk::High | Risk::Critical)
    {
        return None;
    }
    Some(if confidence < 0.4 || risk == Risk::Medium {
        requested.min(32)
    } else {
        requested
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn risk_and_memory_regulate_without_granting_permissions() {
        let low = regulate(Risk::Low, Urgency::Low, 0.8, &[0.5]).unwrap();
        let high = regulate(Risk::High, Urgency::High, 0.2, &[0.5]).unwrap();
        assert!(high.ethics >= 0.95);
        assert!(high.creativity <= 0.35);
        assert!(high.depth <= 0.55);
        assert!(high.q_crystal < low.q_crystal);
        assert_eq!(conversational_limit(Risk::High, 0.8, 48), None);
        assert_eq!(conversational_limit(Risk::Low, 0.0, 48), Some(32));
        assert_eq!(conversational_limit(Risk::Low, 0.8, 48), Some(48));
        assert!(regulate(Risk::Low, Urgency::Low, f64::NAN, &[]).is_none());
    }
}

/// Observed historical outcome, distinct from current ontological truth.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum ExperiencedOutcome {
    Supported, Refuted, Unknown, Conflict, BudgetExceeded, Unrecorded,
}
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct LivedQuery {
    pub reference: String,
    pub query: crate::ontology::Triple,
    pub outcome: ExperiencedOutcome,
}
#[derive(Clone, Debug)]
pub struct ExperienceFusion {
    pub lived: Vec<LivedQuery>,
    pub recalled_refs: Vec<String>,
    pub reviewed_lessons: usize,
    pub rolled_back_lessons: usize,
    pub historical_unknown: usize,
    pub historical_conflict: usize,
}
/// Fuse the whole bounded authorized history of this adapter with a
/// context-specific recall projection. Recall is a reference, not a new event.
/// Assessment outcomes originate from replayed independent graph evaluations.
/// No score here is a confidence probability or a permission.
pub fn fuse_experiences(lived: Vec<LivedQuery>, assessments: &[crate::trainer::Report],
    focus: Option<&crate::ontology::Triple>) -> Option<ExperienceFusion> {
    use std::collections::BTreeSet;
    use crate::trainer::Outcome;
    if lived.len()>256 || assessments.len()>512 {return None;}
    let mut seen=BTreeSet::new();
    if lived.iter().any(|e|e.reference.is_empty()||e.reference.len()>128||!seen.insert(e.reference.as_str())) {return None;}
    let recalled_refs=lived.iter().filter(|e| focus.is_some_and(|f|
        e.query.subject==f.subject||e.query.object==f.object||
        e.query.subject==f.object||e.query.object==f.subject))
        .map(|e|e.reference.clone()).collect();
    let reviewed_lessons=assessments.iter().filter(|r|r.outcome==Outcome::ImprovedExperimental).count();
    let rolled_back_lessons=assessments.len()-reviewed_lessons;
    let historical_unknown=lived.iter().filter(|e|e.outcome==ExperiencedOutcome::Unknown).count();
    let historical_conflict=lived.iter().filter(|e|e.outcome==ExperiencedOutcome::Conflict).count();
    Some(ExperienceFusion{lived,recalled_refs,reviewed_lessons,rolled_back_lessons,historical_unknown,historical_conflict})
}

/// Provenance-preserving experiential inventory. Recalled pointers are not
/// independently verified observations, nor are they additional lived events.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum EpisodeKind { Query, ConversationDeferred, Assessment, NeuronOperation, Delivery, Diagnostic, Blood, EngineEvidence, MemoryReference }
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum EpisodeOutcome { Supported, Refuted, Unknown, Conflict, Budget, Unrecorded, Deferred, Improved, RolledBack, Observed, Registered, Suspended, Resumed, Delivered, Uncertain, Verified, Blocked, ProposedInterpretation, Abstained, RejectedOutput, RecalledOnly }
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Episode {
    pub key:String,
    pub reference:String,
    pub kind:EpisodeKind,
    pub outcome:EpisodeOutcome,
    pub topics:Vec<String>,
    pub mission:Option<String>,
}
#[derive(Clone,Debug)]
pub struct IntegratedHistory {
    pub episodes:Vec<Episode>,
    pub lived_count:usize,
    pub recalled_count:usize,
    pub relevant_keys:Vec<String>,
    pub uncertain_count:usize,
}
pub fn fuse_history(mut episodes:Vec<Episode>, focus:Option<&crate::ontology::Triple>)->Option<IntegratedHistory>{
    use std::collections::BTreeSet;
    let mut ids=BTreeSet::new();
    if episodes.len()>4096||episodes.iter().any(|e|
        e.key.is_empty()||e.key.len()>256||e.reference.is_empty()||e.reference.len()>256||
        e.topics.len()>8||e.topics.iter().any(|t|t.is_empty()||t.len()>128)||
        !ids.insert(e.key.as_str())||
        ((e.kind==EpisodeKind::MemoryReference)!=(e.outcome==EpisodeOutcome::RecalledOnly))
    ){return None;}
    let recalled_count=episodes.iter().filter(|e|e.kind==EpisodeKind::MemoryReference).count();
    let lived_count=episodes.len()-recalled_count;
    let uncertain_count=episodes.iter().filter(|e|matches!(e.outcome,EpisodeOutcome::Uncertain|EpisodeOutcome::Conflict|EpisodeOutcome::Unrecorded)).count();
    episodes.sort_by(|a,b|a.key.cmp(&b.key));
    let relevant_keys=episodes.iter().filter(|e|focus.is_some_and(|f|e.topics.iter().any(|t|t==&f.subject||t==&f.object))).map(|e|e.key.clone()).collect();
    Some(IntegratedHistory{episodes,lived_count,recalled_count,relevant_keys,uncertain_count})
}
