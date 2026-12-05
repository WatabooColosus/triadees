//! Creator proposal boundary. Candidate text is untrusted data, never commands.
//! No review, execution or promotion authority is exposed through this API.
use crate::ontology::{Answer, Error as MatrixError, Matrix, Polarity, Relation, Triple};
use crate::packet::{Binding, Envelope, Organ, Payload, VERSION};
use std::collections::BTreeSet;

const MAX_BYTES: usize = 8192;
const MAX_LINES: usize = 32;
const MAX_CONCEPTS: usize = 16;
const MAX_HYPOTHESES: usize = 16;

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Error {
    InvalidInput,
    Limit,
    LabelConflict,
    Matrix(MatrixError),
    Packet,
}
impl From<MatrixError> for Error {
    fn from(error: MatrixError) -> Self { Self::Matrix(error) }
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Need {
    Research,
    ResolveConflict,
    ExpandBudget,
    AlreadyAnswered,
    MissingConcept,
}

#[derive(Clone, Debug)]
pub struct Batch {
    pub proposed_ids: Vec<String>,
    pub concepts_added: usize,
    pub duplicates: usize,
    pub handoff: Option<Envelope>,
}

fn id(s: &str) -> bool {
    !s.is_empty() && s.len() <= 128 &&
        s.bytes().all(|b| b.is_ascii_alphanumeric() || matches!(b, b':' | b'.' | b'_' | b'-'))
}

pub fn need(matrix: &Matrix, scope: &str, wanted: &Triple) -> Result<Need, Error> {
    match matrix.query(scope, wanted) {
        Ok(Answer::Unknown) => Ok(Need::Research),
        Ok(Answer::Conflict) => Ok(Need::ResolveConflict),
        Ok(Answer::BudgetExceeded) => Ok(Need::ExpandBudget),
        Ok(Answer::Supported(_) | Answer::Refuted(_)) => Ok(Need::AlreadyAnswered),
        Err(MatrixError::UnknownConcept) => Ok(Need::MissingConcept),
        Err(e) => Err(e.into()),
    }
}

enum Candidate {
    Concept(String, String),
    Hypothesis(Triple, Polarity),
}

/// Strict tab-separated candidate protocol:
/// C <id> <label>
/// H <subject> <is-a|instance-of|related-to> <object> <supports|refutes>
/// Scope, run and source are independently supplied, not parsed from model output.
fn parse(raw: &str) -> Result<Vec<Candidate>, Error> {
    if raw.is_empty() || raw.len() > MAX_BYTES { return Err(Error::Limit); }
    let mut result = Vec::new();
    let mut concepts = 0;
    let mut hypotheses = 0;
    for line in raw.lines() {
        if result.len() >= MAX_LINES { return Err(Error::Limit); }
        let f: Vec<&str> = line.split('\t').collect();
        match f.as_slice() {
            ["C", key, label] if id(key) && !label.trim().is_empty() &&
                label.len() <= 256 && !label.chars().any(char::is_control) &&
                !label.contains("<|") => {
                concepts += 1;
                result.push(Candidate::Concept((*key).into(), (*label).into()));
            }
            ["H", subject, relation, object, polarity] if id(subject) && id(object) => {
                let relation = match *relation {
                    "is-a" => Relation::IsA,
                    "instance-of" => Relation::InstanceOf,
                    "related-to" => Relation::RelatedTo,
                    _ => return Err(Error::InvalidInput),
                };
                let polarity = match *polarity {
                    "supports" => Polarity::Supports,
                    "refutes" => Polarity::Refutes,
                    _ => return Err(Error::InvalidInput),
                };
                hypotheses += 1;
                result.push(Candidate::Hypothesis(Triple { subject: (*subject).into(), relation,
                    object: (*object).into() }, polarity));
            }
            _ => return Err(Error::InvalidInput),
        }
    }
    if concepts > MAX_CONCEPTS || hypotheses > MAX_HYPOTHESES { return Err(Error::Limit); }
    if hypotheses == 0 { return Err(Error::InvalidInput); }
    Ok(result)
}

/// Atomic in-memory proposal ingestion. New concepts and claims appear only
/// if the whole batch and handoff validate. No claim becomes reviewed.
pub fn propose_batch(matrix: &mut Matrix, scope: &str, run: &str, source: &str,
                     now_ms: u64, raw: &str) -> Result<Batch, Error> {
    if !id(scope) || !id(run) || run.len() > 96 || !id(source) || now_ms == 0 {
        return Err(Error::InvalidInput);
    }
    let candidates = parse(raw)?;
    let mut working = matrix.clone();
    let mut added = 0;
    let mut duplicates = 0;
    let mut seen_concepts = BTreeSet::new();
    for c in &candidates {
        if let Candidate::Concept(key,label) = c {
            if !seen_concepts.insert(key) { return Err(Error::InvalidInput); }
            match working.concept_label(scope,key)? {
                Some(old) if old != label => return Err(Error::LabelConflict),
                Some(_) => {},
                None => { working.concept(scope,key,label)?; added += 1; }
            }
        }
    }
    let mut proposed_ids = Vec::new();
    for (index,c) in candidates.into_iter().enumerate() {
        if let Candidate::Hypothesis(triple,polarity) = c {
            if working.has_claim(scope,&triple,polarity)? {
                duplicates += 1;
                continue;
            }
            let key = format!("{run}:hyp:{index}");
            working.propose(scope,&key,triple,polarity,source)?;
            proposed_ids.push(key);
        }
    }
    let handoff = if proposed_ids.is_empty() {
        // A duplicate-only batch cannot inject unused new vocabulary.
        if added != 0 { return Err(Error::InvalidInput); }
        None
    } else {
        let envelope = Envelope {
            version: VERSION,
            packet_id: format!("{run}:creator-handoff"),
            run_id: run.into(),
            scope: scope.into(),
            producer: Organ::Creator,
            created_at_ms: now_ms,
            evidence_refs: vec![source.into()],
            payload: Payload::CompetencyProposal {
                domain: "ontology".into(),
                objective: format!("Independently assess these unreviewed claims: {}", proposed_ids.join(",")),
            },
        };
        envelope.validate(&Binding {scope,run_id:run,producer:Organ::Creator,
            receiver:Organ::Trainer,now_ms}).map_err(|_| Error::Packet)?;
        Some(envelope)
    };
    *matrix = working;
    Ok(Batch { proposed_ids, concepts_added: added, duplicates, handoff })
}

#[cfg(test)]
mod tests {
    use super::*;
    fn wanted() -> Triple {
        Triple {subject:"alpha".into(),relation:Relation::IsA,object:"beta".into()}
    }
    const INPUT: &str = "C\talpha\tAlpha\nC\tbeta\tBeta\nH\talpha\tis-a\tbeta\tsupports";
    #[test]
    fn proposes_without_promoting_and_handoff_is_bound() {
        let mut m=Matrix::new("lab").unwrap();
        assert_eq!(need(&m,"lab",&wanted()),Ok(Need::MissingConcept));
        let b=propose_batch(&mut m,"lab","r1","source:1",1,INPUT).unwrap();
        assert_eq!(b.concepts_added,2);
        assert_eq!(b.proposed_ids,vec!["r1:hyp:2"]);
        assert_eq!(need(&m,"lab",&wanted()),Ok(Need::Research));
        let handoff=b.handoff.unwrap();
        assert!(handoff.validate(&Binding{scope:"lab",run_id:"r1",producer:Organ::Creator,
            receiver:Organ::Trainer,now_ms:1}).is_ok());
        assert!(handoff.validate(&Binding{scope:"lab",run_id:"r1",producer:Organ::Creator,
            receiver:Organ::Central,now_ms:1}).is_err());
    }
    #[test]
    fn duplicate_is_not_a_second_lesson() {
        let mut m=Matrix::new("lab").unwrap();
        propose_batch(&mut m,"lab","r1","source:1",1,INPUT).unwrap();
        let b=propose_batch(&mut m,"lab","r2","source:2",2,INPUT).unwrap();
        assert_eq!(b.duplicates,1);
        assert!(b.proposed_ids.is_empty() && b.handoff.is_none());
    }
    #[test]
    fn malformed_or_unknown_reference_rolls_back_everything() {
        let mut m=Matrix::new("lab").unwrap();
        let raw=format!("{INPUT}\nH\talpha\tis-a\tmissing\tsupports");
        assert!(propose_batch(&mut m,"lab","r1","source:1",1,&raw).is_err());
        assert_eq!(need(&m,"lab",&wanted()),Ok(Need::MissingConcept));
        for raw in ["review\talpha", "H\talpha\tgrant-permission\tbeta\tsupports",
            "C\talpha\t<|system|>\nH\talpha\tis-a\tbeta\tsupports"] {
            assert!(propose_batch(&mut m,"lab","r1","source:1",1,raw).is_err());
        }
        assert!(propose_batch(&mut m,"other","r1","source:1",1,INPUT).is_err());
    }
    #[test]
    fn labels_cannot_overwrite_and_review_requires_separate_adapter() {
        let mut m=Matrix::new("lab").unwrap();
        let b=propose_batch(&mut m,"lab","r1","source:1",1,INPUT).unwrap();
        let raw=INPUT.replace("Alpha","Different");
        assert_eq!(propose_batch(&mut m,"lab","r2","source:2",2,&raw).unwrap_err(),Error::LabelConflict);
        m.review_from_trusted_adapter("lab",&b.proposed_ids[0],"independent:1").unwrap();
        assert_eq!(need(&m,"lab",&wanted()),Ok(Need::AlreadyAnswered));
    }
}
