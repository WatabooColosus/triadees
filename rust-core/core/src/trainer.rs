//! Experimental educational assessment. The independent catalog is supplied by
//! a trusted test adapter, NOT the Creator, model text or self-reported scores.
//! This module tests graph learning, not modification of model weights.
use crate::ontology::{Answer, Error as MatrixError, Matrix, Polarity, Triple};
use crate::packet::{Binding, Envelope, Organ, Payload};
use std::collections::BTreeSet;

const MAX_CASES: usize = 32;
const MAX_CLAIMS: usize = 16;

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Error {
    InvalidHandoff,
    InvalidAssessment,
    Matrix(MatrixError),
}
impl From<MatrixError> for Error {
    fn from(e: MatrixError) -> Self { Self::Matrix(e) }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Expected { Supported, Refuted, Unknown }

#[derive(Clone, Debug)]
pub struct Case {
    pub id: String,
    pub query: Triple,
    pub expected: Expected,
}

#[derive(Clone, Debug)]
pub struct IndependentEvidence {
    pub claim_id: String,
    pub triple: Triple,
    pub polarity: Polarity,
    pub reference: String,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Outcome {
    ImprovedExperimental,
    NeutralRollback,
    RegressionRollback,
    EvidenceMismatch,
}

#[derive(Clone, Debug)]
pub struct Report {
    pub outcome: Outcome,
    pub baseline_correct: usize,
    pub post_correct: usize,
    pub cases: usize,
    pub transfer_cases: usize,
    pub transfer_improved: usize,
    pub reviewed: usize,
    pub regressions: usize,
    pub model_calls: usize,
}

fn id(s: &str) -> bool {
    !s.is_empty() && s.len() <= 128 &&
        s.bytes().all(|b| b.is_ascii_alphanumeric() || matches!(b,b':'|b'.'|b'_'|b'-'))
}

fn correct(answer: &Answer, expected: Expected) -> bool {
    matches!((answer,expected),
        (Answer::Supported(_),Expected::Supported) |
        (Answer::Refuted(_),Expected::Refuted) |
        (Answer::Unknown,Expected::Unknown))
}

fn scores(matrix: &Matrix, scope: &str, cases: &[Case]) -> Result<Vec<bool>, Error> {
    cases.iter().map(|case| {
        let answer=matrix.query(scope,&case.query)?;
        Ok(correct(&answer,case.expected))
    }).collect()
}

/// Only the trusted assessment adapter supplies expected outcomes and evidence.
/// Candidate IDs must agree exactly with the validated Creator handoff.
/// The caller owns an experimental Matrix; no production promotion exists.
pub fn assess(
    matrix: &mut Matrix,
    binding: &Binding<'_>,
    handoff: &Envelope,
    evidence: &[IndependentEvidence],
    cases: &[Case],
) -> Result<Report, Error> {
    if binding.producer != Organ::Creator || binding.receiver != Organ::Trainer {
        return Err(Error::InvalidHandoff);
    }
    handoff.validate(binding).map_err(|_| Error::InvalidHandoff)?;
    let Payload::CompetencyProposal { domain, objective }=&handoff.payload else {
        return Err(Error::InvalidHandoff);
    };
    if domain != "ontology" { return Err(Error::InvalidHandoff); }
    let ids=objective.strip_prefix("Independently assess these unreviewed claims: ")
        .ok_or(Error::InvalidHandoff)?;
    let ids:Vec<&str>=ids.split(',').collect();
    if ids.is_empty() || ids.len()>MAX_CLAIMS || evidence.len()!=ids.len() ||
        ids.iter().any(|key| !id(key)) ||
        ids.iter().copied().collect::<BTreeSet<_>>().len()!=ids.len() {
        return Err(Error::InvalidHandoff);
    }
    if cases.len()<3 || cases.len()>MAX_CASES ||
        cases.iter().any(|c| !id(&c.id)) ||
        cases.iter().map(|c| &c.id).collect::<BTreeSet<_>>().len()!=cases.len() ||
        cases.iter().map(|c| &c.query).collect::<BTreeSet<_>>().len()!=cases.len() {
        return Err(Error::InvalidAssessment);
    }
    let mut pending=Vec::new();
    let mut references=BTreeSet::new();
    for key in &ids {
        let (triple,polarity,source)=matrix.pending_claim(binding.scope,key)?;
        if !handoff.evidence_refs.contains(&source) { return Err(Error::InvalidHandoff); }
        let Some(e)=evidence.iter().find(|e| e.claim_id==*key) else {return Err(Error::InvalidAssessment);};
        if !id(&e.reference) || handoff.evidence_refs.contains(&e.reference) ||
            e.reference==source || !references.insert(&e.reference) {
            return Err(Error::InvalidAssessment);
        }
        if e.triple!=triple || e.polarity!=polarity {
            return Ok(Report{outcome:Outcome::EvidenceMismatch,baseline_correct:0,post_correct:0,
                cases:0,transfer_cases:0,transfer_improved:0,reviewed:0,regressions:0,model_calls:0});
        }
        pending.push((key,triple,&e.reference));
    }
    let transfer:Vec<bool>=cases.iter().map(|case| !pending.iter().any(|(_,t,_)| t==&case.query)).collect();
    let transfer_cases=transfer.iter().filter(|&&v|v).count();
    // Require distinct direct test, transfer test and open-world control.
    if transfer_cases==0 || transfer_cases==cases.len() ||
        !cases.iter().any(|c| c.expected==Expected::Unknown) {
        return Err(Error::InvalidAssessment);
    }
    let baseline=scores(matrix,binding.scope,cases)?;
    let mut working=matrix.clone();
    for (key,_,reference) in &pending {
        working.review_from_trusted_adapter(binding.scope,key,reference)?;
    }
    let post=scores(&working,binding.scope,cases)?;
    let baseline_correct=baseline.iter().filter(|&&x|x).count();
    let post_correct=post.iter().filter(|&&x|x).count();
    let regressions=baseline.iter().zip(&post).filter(|(a,b)| **a && !**b).count();
    let transfer_improved=baseline.iter().zip(&post).zip(&transfer)
        .filter(|((a,b),t)| !**a && **b && **t).count();
    // Every expected outcome must hold after the lesson; a gain in one
    // case may never compensate for a regression or a wrong control.
    let outcome=if regressions>0 {Outcome::RegressionRollback}
        else if post_correct==cases.len() && post_correct>baseline_correct && transfer_improved>0 {
            Outcome::ImprovedExperimental
        } else {Outcome::NeutralRollback};
    let reviewed=if outcome==Outcome::ImprovedExperimental {
        *matrix=working;
        pending.len()
    } else {0};
    Ok(Report{outcome,baseline_correct,post_correct,cases:cases.len(),transfer_cases,
        transfer_improved,reviewed,regressions,model_calls:0})
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{creator::propose_batch,ontology::Relation};
    fn t(a:&str,b:&str)->Triple {Triple{subject:a.into(),relation:Relation::IsA,object:b.into()}}
    fn fixture()->(Matrix,Envelope,Vec<IndependentEvidence>,Vec<Case>){
        let mut m=Matrix::new("lab").unwrap();
        for key in ["a","b","c","d"] {m.concept("lab",key,key).unwrap();}
        m.propose("lab","seed",t("b","c"),Polarity::Supports,"seed:source").unwrap();
        m.review_from_trusted_adapter("lab","seed","seed:review").unwrap();
        let b=propose_batch(&mut m,"lab","r1","creator:source",1,"H\ta\tis-a\tb\tsupports").unwrap();
        let e=vec![IndependentEvidence{claim_id:b.proposed_ids[0].clone(),triple:t("a","b"),
            polarity:Polarity::Supports,reference:"assessor:source".into()}];
        let cases=vec![
            Case{id:"direct".into(),query:t("a","b"),expected:Expected::Supported},
            Case{id:"transfer".into(),query:t("a","c"),expected:Expected::Supported},
            Case{id:"control".into(),query:t("a","d"),expected:Expected::Unknown},
        ];
        (m,b.handoff.unwrap(),e,cases)
    }
    fn binding()->Binding<'static>{Binding{scope:"lab",run_id:"r1",producer:Organ::Creator,receiver:Organ::Trainer,now_ms:2}}
    #[test]
    fn actual_graph_queries_demonstrate_transfer() {
        let (mut m,h,e,c)=fixture();
        let r=assess(&mut m,&binding(),&h,&e,&c).unwrap();
        assert_eq!((r.outcome,r.baseline_correct,r.post_correct,r.transfer_improved,r.reviewed),
            (Outcome::ImprovedExperimental,1,3,1,1));
        assert!(matches!(m.query("lab",&t("a","c")),Ok(Answer::Supported(p)) if p.len()==2));
    }
    #[test]
    fn mismatched_evidence_never_changes_matrix(){
        let (mut m,h,mut e,c)=fixture();
        e[0].polarity=Polarity::Refutes;
        assert_eq!(assess(&mut m,&binding(),&h,&e,&c).unwrap().outcome,Outcome::EvidenceMismatch);
        assert_eq!(m.query("lab",&t("a","b")),Ok(Answer::Unknown));
    }
    #[test]
    fn regression_is_rolled_back(){
        let (mut m,h,e,mut c)=fixture();
        c[1].expected=Expected::Unknown;
        let r=assess(&mut m,&binding(),&h,&e,&c).unwrap();
        assert_eq!(r.outcome,Outcome::RegressionRollback);
        assert_eq!(r.reviewed,0);
        assert_eq!(m.query("lab",&t("a","c")),Ok(Answer::Unknown));
    }
    #[test]
    fn no_self_review_or_cross_scope_or_duplicate_cases(){
        let (mut m,h,mut e,mut c)=fixture();
        e[0].reference="creator:source".into();
        assert!(assess(&mut m,&binding(),&h,&e,&c).is_err());
        e[0].reference="assessor:source".into();
        let mut b=binding();b.scope="other";
        assert!(assess(&mut m,&b,&h,&e,&c).is_err());
        c[1].query=c[0].query.clone();
        assert!(assess(&mut m,&binding(),&h,&e,&c).is_err());
    }
}
