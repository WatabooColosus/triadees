//! Bounded scoped ontology. Evidence review is a trusted adapter boundary,
//! not authentication or proof of real-world truth. No model execution.
use std::collections::{BTreeMap, BTreeSet, VecDeque};

const MAX_CONCEPTS: usize = 2048;
const MAX_CLAIMS: usize = 8192;
const MAX_DEPTH: usize = 12;
const MAX_VISITS: usize = 2048;

#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord)]
pub enum Relation {
    IsA,
    InstanceOf,
    RelatedTo,
}

#[derive(Clone, Debug, PartialEq, Eq, PartialOrd, Ord)]
pub struct Triple {
    pub subject: String,
    pub relation: Relation,
    pub object: String,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Polarity {
    Supports,
    Refutes,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Error {
    Invalid,
    WrongScope,
    UnknownConcept,
    Duplicate,
    Limit,
    UnknownClaim,
    InvalidReview,
}

#[derive(Clone, Debug)]
struct Claim {
    triple: Triple,
    polarity: Polarity,
    source: String,
    reviewed: Option<String>,
    revoked: bool,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Step {
    pub claim_id: String,
    pub triple: Triple,
    pub evidence_ref: String,
    pub review_ref: String,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Answer {
    Supported(Vec<Step>),
    Refuted(Vec<Step>),
    Conflict,
    Unknown,
    BudgetExceeded,
}

#[derive(Clone)]
pub struct Matrix {
    scope: String,
    concepts: BTreeMap<String, String>,
    claims: BTreeMap<String, Claim>,
}

fn id(s: &str) -> bool {
    !s.is_empty() && s.len() <= 128 &&
        s.bytes().all(|b| b.is_ascii_alphanumeric() || matches!(b, b':' | b'.' | b'_' | b'-'))
}

impl Matrix {
    pub fn new(scope: &str) -> Result<Self, Error> {
        if !id(scope) { return Err(Error::Invalid); }
        Ok(Self { scope: scope.into(), concepts: BTreeMap::new(), claims: BTreeMap::new() })
    }

    fn scope(&self, scope: &str) -> Result<(), Error> {
        if self.scope != scope { Err(Error::WrongScope) } else { Ok(()) }
    }

    fn triple(&self, triple: &Triple) -> Result<(), Error> {
        if !self.concepts.contains_key(&triple.subject) || !self.concepts.contains_key(&triple.object) {
            return Err(Error::UnknownConcept);
        }
        if triple.subject == triple.object { return Err(Error::Invalid); }
        Ok(())
    }

    pub fn concept(&mut self, scope: &str, key: &str, label: &str) -> Result<(), Error> {
        self.scope(scope)?;
        if !id(key) || label.trim().is_empty() || label.len() > 256 || label.chars().any(char::is_control) {
            return Err(Error::Invalid);
        }
        if self.concepts.contains_key(key) { return Err(Error::Duplicate); }
        if self.concepts.len() >= MAX_CONCEPTS { return Err(Error::Limit); }
        self.concepts.insert(key.into(), label.into());
        Ok(())
    }

    pub(crate) fn vocabulary(&self, scope: &str) -> Result<Vec<(&str,&str)>, Error> {
        self.scope(scope)?;
        Ok(self.concepts.iter().map(|(k,v)|(k.as_str(),v.as_str())).collect())
    }

    pub(crate) fn concept_label(&self, scope: &str, key: &str) -> Result<Option<&str>, Error> {
        self.scope(scope)?;
        Ok(self.concepts.get(key).map(String::as_str))
    }

    pub(crate) fn has_claim(&self, scope: &str, triple: &Triple, polarity: Polarity) -> Result<bool, Error> {
        self.scope(scope)?;
        Ok(self.claims.values().any(|c| &c.triple == triple && c.polarity == polarity && !c.revoked))
    }

    pub(crate) fn pending_claim(&self, scope: &str, key: &str) -> Result<(Triple, Polarity, String), Error> {
        self.scope(scope)?;
        let c = self.claims.get(key).ok_or(Error::UnknownClaim)?;
        if c.revoked || c.reviewed.is_some() { return Err(Error::InvalidReview); }
        Ok((c.triple.clone(), c.polarity, c.source.clone()))
    }

    /// All new claims are hypotheses, including claims from a model.
    pub fn propose(&mut self, scope: &str, key: &str, triple: Triple,
                   polarity: Polarity, source: &str) -> Result<(), Error> {
        self.scope(scope)?;
        self.triple(&triple)?;
        if !id(key) || !id(source) { return Err(Error::Invalid); }
        if self.claims.contains_key(key) { return Err(Error::Duplicate); }
        if self.claims.len() >= MAX_CLAIMS { return Err(Error::Limit); }
        self.claims.insert(key.into(), Claim { triple, polarity, source: source.into(),
            reviewed: None, revoked: false });
        Ok(())
    }

    /// Called ONLY by the trusted independent assessment adapter.
    /// Reference inequality prevents self-reference but does not prove independence.
    pub fn review_from_trusted_adapter(&mut self, scope: &str, key: &str,
                                       review_ref: &str) -> Result<(), Error> {
        self.scope(scope)?;
        let c = self.claims.get_mut(key).ok_or(Error::UnknownClaim)?;
        if !id(review_ref) || review_ref == c.source || c.reviewed.is_some() || c.revoked {
            return Err(Error::InvalidReview);
        }
        c.reviewed = Some(review_ref.into());
        Ok(())
    }

    pub fn revoke(&mut self, scope: &str, key: &str) -> Result<(), Error> {
        self.scope(scope)?;
        self.claims.get_mut(key).ok_or(Error::UnknownClaim)?.revoked = true;
        Ok(())
    }

    /// Open-world, positive taxonomic entailment only. No negation-as-failure.
    /// Conflicted edges are not used as premises. Negative edges are direct
    /// evidence only, not inherited. No transitivity for RelatedTo.
    pub fn query(&self, scope: &str, wanted: &Triple) -> Result<Answer, Error> {
        self.scope(scope)?;
        self.triple(wanted)?;
        let mut positive: BTreeMap<Triple, Step> = BTreeMap::new();
        let mut negative: BTreeMap<Triple, Step> = BTreeMap::new();
        for (key, c) in &self.claims {
            if c.revoked { continue; }
            let Some(review) = &c.reviewed else { continue; };
            let step = Step { claim_id: key.clone(), triple: c.triple.clone(),
                evidence_ref: c.source.clone(), review_ref: review.clone() };
            let map = if c.polarity == Polarity::Supports { &mut positive } else { &mut negative };
            map.entry(c.triple.clone()).or_insert(step);
        }
        let direct_negative = negative.get(wanted).cloned();
        if let Some(step) = positive.get(wanted) {
            return Ok(if direct_negative.is_some() { Answer::Conflict }
                else { Answer::Supported(vec![step.clone()]) });
        }
        if wanted.relation == Relation::RelatedTo {
            return Ok(direct_negative.map_or(Answer::Unknown, |s| Answer::Refuted(vec![s])));
        }
        let mut adjacency: BTreeMap<&str, Vec<&Step>> = BTreeMap::new();
        for (triple, step) in &positive {
            if negative.contains_key(triple) { continue; }
            if matches!(triple.relation, Relation::IsA | Relation::InstanceOf) {
                adjacency.entry(&triple.subject).or_default().push(step);
            }
        }
        let mut queue = VecDeque::from([(wanted.subject.as_str(), Vec::<Step>::new())]);
        let mut visited = BTreeSet::from([wanted.subject.as_str()]);
        let mut visits = 0;
        let mut truncated = false;
        while let Some((current, proof)) = queue.pop_front() {
            let required = if proof.is_empty() { wanted.relation } else { Relation::IsA };
            for step in adjacency.get(current).into_iter().flatten() {
                if step.triple.relation != required { continue; }
                let next = step.triple.object.as_str();
                if visited.contains(next) { continue; }
                if proof.len() >= MAX_DEPTH || visits >= MAX_VISITS {
                    truncated = true;
                    continue;
                }
                visits += 1;
                let mut candidate = proof.clone();
                candidate.push((*step).clone());
                // A reviewed negative assertion about an inferred intermediate
                // relation blocks that path too.
                let intermediate = Triple { subject: wanted.subject.clone(),
                    relation: wanted.relation, object: next.into() };
                if next == wanted.object {
                    return Ok(if direct_negative.is_some() { Answer::Conflict }
                        else { Answer::Supported(candidate) });
                }
                if negative.contains_key(&intermediate) { continue; }
                visited.insert(next);
                queue.push_back((next, candidate));
            }
        }
        Ok(if truncated { Answer::BudgetExceeded }
            else { direct_negative.map_or(Answer::Unknown, |s| Answer::Refuted(vec![s])) })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn triple(a: &str, relation: Relation, b: &str) -> Triple {
        Triple { subject: a.into(), relation, object: b.into() }
    }

    fn matrix() -> Matrix {
        let mut m = Matrix::new("lab").unwrap();
        for key in ["luna", "dog", "mammal", "animal", "plant"] {
            m.concept("lab", key, key).unwrap();
        }
        m
    }

    fn reviewed(m: &mut Matrix, key: &str, t: Triple, p: Polarity) {
        m.propose("lab", key, t, p, &format!("source:{key}")).unwrap();
        m.review_from_trusted_adapter("lab", key, &format!("review:{key}")).unwrap();
    }

    #[test]
    fn hypotheses_do_not_answer_and_reviews_are_explicit() {
        let mut m = matrix();
        let t = triple("dog", Relation::IsA, "mammal");
        m.propose("lab", "h1", t.clone(), Polarity::Supports, "source:1").unwrap();
        assert_eq!(m.query("lab", &t), Ok(Answer::Unknown));
        assert_eq!(m.review_from_trusted_adapter("lab", "h1", "source:1"), Err(Error::InvalidReview));
        m.review_from_trusted_adapter("lab", "h1", "review:1").unwrap();
        assert!(matches!(m.query("lab", &t), Ok(Answer::Supported(p)) if p.len()==1));
        m.revoke("lab", "h1").unwrap();
        assert_eq!(m.query("lab", &t), Ok(Answer::Unknown));
        assert_eq!(m.review_from_trusted_adapter("lab", "h1", "review:2"), Err(Error::InvalidReview));
    }

    #[test]
    fn instance_inherits_taxonomy_with_proof_and_revocation() {
        let mut m = matrix();
        reviewed(&mut m, "a", triple("luna", Relation::InstanceOf, "dog"), Polarity::Supports);
        reviewed(&mut m, "b", triple("dog", Relation::IsA, "mammal"), Polarity::Supports);
        reviewed(&mut m, "c", triple("mammal", Relation::IsA, "animal"), Polarity::Supports);
        let t = triple("luna", Relation::InstanceOf, "animal");
        assert!(matches!(m.query("lab", &t), Ok(Answer::Supported(p)) if p.len()==3 && p[1].claim_id=="b"));
        m.revoke("lab", "b").unwrap();
        assert_eq!(m.query("lab", &t), Ok(Answer::Unknown));
    }

    #[test]
    fn contradictions_and_unknowns_do_not_become_facts() {
        let mut m = matrix();
        let t = triple("dog", Relation::IsA, "mammal");
        reviewed(&mut m, "a", t.clone(), Polarity::Supports);
        reviewed(&mut m, "b", t.clone(), Polarity::Refutes);
        assert_eq!(m.query("lab", &t), Ok(Answer::Conflict));
        reviewed(&mut m, "c", triple("mammal", Relation::IsA, "animal"), Polarity::Supports);
        assert_eq!(m.query("lab", &triple("dog", Relation::IsA, "animal")), Ok(Answer::Unknown));
        assert_eq!(m.query("lab", &triple("dog", Relation::IsA, "plant")), Ok(Answer::Unknown));
        m.revoke("lab", "a").unwrap();
        assert!(matches!(m.query("lab", &t), Ok(Answer::Refuted(_))));
    }

    #[test]
    fn indirect_positive_and_direct_negative_conflict() {
        let mut m = matrix();
        reviewed(&mut m, "a", triple("dog", Relation::IsA, "mammal"), Polarity::Supports);
        reviewed(&mut m, "b", triple("mammal", Relation::IsA, "animal"), Polarity::Supports);
        let t = triple("dog", Relation::IsA, "animal");
        reviewed(&mut m, "c", t.clone(), Polarity::Refutes);
        assert_eq!(m.query("lab", &t), Ok(Answer::Conflict));
    }

    #[test]
    fn cycles_terminate_and_non_taxonomic_edges_do_not_inherit() {
        let mut m = matrix();
        reviewed(&mut m, "a", triple("dog", Relation::IsA, "mammal"), Polarity::Supports);
        reviewed(&mut m, "b", triple("mammal", Relation::IsA, "dog"), Polarity::Supports);
        reviewed(&mut m, "c", triple("mammal", Relation::RelatedTo, "animal"), Polarity::Supports);
        assert_eq!(m.query("lab", &triple("dog", Relation::IsA, "animal")), Ok(Answer::Unknown));
        assert_eq!(m.query("lab", &triple("dog", Relation::RelatedTo, "animal")), Ok(Answer::Unknown));
        assert_eq!(m.query("other", &triple("dog", Relation::IsA, "mammal")), Err(Error::WrongScope));
    }

    #[test]
    fn depth_exhaustion_is_not_false() {
        let mut m = Matrix::new("lab").unwrap();
        for i in 0..=14 { m.concept("lab", &format!("n{i}"), "concept").unwrap(); }
        for i in 0..14 { reviewed(&mut m, &format!("edge{i}"),
            triple(&format!("n{i}"), Relation::IsA, &format!("n{}",i+1)), Polarity::Supports); }
        assert_eq!(m.query("lab", &triple("n0", Relation::IsA, "n14")), Ok(Answer::BudgetExceeded));
    }
}
