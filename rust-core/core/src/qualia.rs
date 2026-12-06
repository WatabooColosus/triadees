//! Bounded education feedback, derived from functional measurements.
//! This is a lab projection of Qualia, not a subjective experience or
//! a trusted evidence issuer. No model text becomes an executable instruction.
use crate::education::{Decision, Evaluation};
use crate::packet::{Binding, Envelope, Organ, Payload, VERSION};

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Need {
    Observe,
    Research,
    ReviewRegression,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Error {
    InvalidAssessment,
    InvalidPacket,
}

#[derive(Clone, Debug)]
pub struct Feedback {
    pub experience: Envelope,
    pub proposal: Option<Envelope>,
    pub need: Need,
}

pub fn education_feedback(
    scope: &str,
    run: &str,
    evidence: &str,
    evaluation: Evaluation,
) -> Result<Feedback, Error> {
    let (Some(before), Some(after)) = (evaluation.baseline, evaluation.post) else {
        return Err(Error::InvalidAssessment);
    };
    if before > 10000
        || after > 10000
        || evaluation.runs < 5
        || evaluation.cases < 3
        || evaluation.cases > evaluation.runs
        || evaluation.runs > 256
        || matches!(
            evaluation.decision,
            Decision::Invalid | Decision::Insufficient
        )
    {
        return Err(Error::InvalidAssessment);
    }
    let need = match evaluation.decision {
        Decision::RegressionRollback | Decision::DegradedRollback => Need::ReviewRegression,
        _ if after < 9000 => Need::Research,
        _ => Need::Observe,
    };
    let observation = format!(
        "Functional paired assessment: baseline={before}/10000 post={after}/10000; runs={}; cases={}; decision={:?}",
        evaluation.runs, evaluation.cases, evaluation.decision
    );
    let experience = Envelope {
        version: VERSION,
        packet_id: format!("{run}:experience"),
        run_id: run.into(),
        scope: scope.into(),
        producer: Organ::Qualia,
        created_at_ms: 1,
        evidence_refs: vec![evidence.into()],
        payload: Payload::Experience {
            mission: "education-feedback-v1".into(),
            observation,
        },
    };
    experience
        .validate(&Binding {
            scope,
            run_id: run,
            producer: Organ::Qualia,
            receiver: Organ::Central,
            now_ms: 2,
        })
        .map_err(|_| Error::InvalidPacket)?;
    let proposal = if need == Need::Research {
        let p = Envelope {
            version: VERSION,
            packet_id: format!("{run}:proposal"),
            run_id: run.into(),
            scope: scope.into(),
            producer: Organ::Creator,
            created_at_ms: 2,
            evidence_refs: vec![evidence.into(), experience.packet_id.clone()],
            payload: Payload::CompetencyProposal {
                domain: "learning".into(),
                objective:
                    "Investigate the remaining functional deficit before preparing a new lesson."
                        .into(),
            },
        };
        p.validate(&Binding {
            scope,
            run_id: run,
            producer: Organ::Creator,
            receiver: Organ::Trainer,
            now_ms: 2,
        })
        .map_err(|_| Error::InvalidPacket)?;
        Some(p)
    } else {
        None
    };
    Ok(Feedback {
        experience,
        proposal,
        need,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    fn fixture(post: u16, decision: Decision) -> Evaluation {
        Evaluation {
            decision,
            baseline: Some(4000),
            post: Some(post),
            runs: 5,
            cases: 5,
        }
    }

    #[test]
    fn remaining_deficit_proposes_research_not_a_certified_skill() {
        let feedback = education_feedback(
            "lab",
            "run",
            "archive:session",
            fixture(8000, Decision::ImprovedExperimental),
        )
        .unwrap();
        assert_eq!(feedback.need, Need::Research);
        let proposal = feedback.proposal.unwrap();
        assert_eq!(proposal.producer, Organ::Creator);
        assert!(matches!(
            proposal.payload,
            Payload::CompetencyProposal { .. }
        ));
        assert_eq!(proposal.evidence_refs.len(), 2);
    }

    #[test]
    fn regression_is_quarantined_and_high_scores_do_not_spawn_proposals() {
        for (evaluation, need) in [
            (
                fixture(2000, Decision::DegradedRollback),
                Need::ReviewRegression,
            ),
            (
                fixture(10000, Decision::ImprovedExperimental),
                Need::Observe,
            ),
        ] {
            let feedback = education_feedback("lab", "run", "archive:session", evaluation).unwrap();
            assert_eq!(feedback.need, need);
            assert!(feedback.proposal.is_none());
        }
    }

    #[test]
    fn invalid_or_unreferenced_measurement_cannot_generate_feedback() {
        let mut assessment = fixture(8000, Decision::ImprovedExperimental);
        assessment.runs = 4;
        assert!(education_feedback("lab", "run", "evidence", assessment).is_err());
        assert!(education_feedback(
            "lab",
            "run",
            "",
            fixture(8000, Decision::ImprovedExperimental)
        )
        .is_err());
    }
}
