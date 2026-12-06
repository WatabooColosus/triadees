//! Qualia cognitive demand planner. Functional observations, not feelings.
//! No research, permission, scheduling, or model calls occur here.
use crate::{creator::{need, Need}, ontology::{Matrix, Triple}, trainer::{Outcome, Report}};
use std::collections::{BTreeMap,BTreeSet};

const MAX_OBSERVATIONS: usize=512;
const MAX_TARGETS: usize=128;

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Error { Invalid, Duplicate, Limit, Query, WrongScope }

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Action { ReviewRegression, ReviewEvidence, ResolveConflict, ExpandVocabulary, Research, ReviewBudget }

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Target { Query(Triple), Assessment(String) }

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Mission {
    pub target:Target,
    pub action:Action,
    pub priority:u16,
    pub observations:usize,
    pub evidence_refs:Vec<String>,
}

#[derive(Clone, Debug)]
struct Signal { need:Need, refs:Vec<String> }

pub struct Qualia {
    scope:String,
    seen:BTreeSet<String>,
    queries:BTreeMap<Triple,Signal>,
    assessments:BTreeMap<String,(Outcome,String)>,
}

fn id(s:&str)->bool {
    !s.is_empty()&&s.len()<=128&&s.bytes().all(|b|b.is_ascii_alphanumeric()||matches!(b,b':'|b'.'|b'_'|b'-'))
}

impl Qualia {
    pub fn new(scope:&str)->Result<Self,Error> {
        if !id(scope){return Err(Error::Invalid);}
        Ok(Self{scope:scope.into(),seen:BTreeSet::new(),queries:BTreeMap::new(),assessments:BTreeMap::new()})
    }
    fn check(&self,scope:&str,reference:&str)->Result<(),Error>{
        if self.scope!=scope{return Err(Error::WrongScope);}
        if !id(reference){return Err(Error::Invalid);}
        if self.seen.contains(reference){return Err(Error::Duplicate);}
        if self.seen.len()>=MAX_OBSERVATIONS{return Err(Error::Limit);}
        Ok(())
    }
    /// Query result comes from the actual graph, not a model's confidence.
    /// Distinct event IDs must be supplied by a trusted observation adapter.
    pub fn observe(&mut self,scope:&str,matrix:&Matrix,query:&Triple,reference:&str)->Result<Need,Error>{
        self.check(scope,reference)?;
        if !id(&query.subject)||!id(&query.object)||query.subject==query.object{return Err(Error::Invalid);}
        let n=need(matrix,scope,query).map_err(|_|Error::Query)?;
        if n==Need::AlreadyAnswered {
            self.queries.remove(query);
        } else {
            if !self.queries.contains_key(query)&&self.queries.len()+self.assessments.len()>=MAX_TARGETS{return Err(Error::Limit);}
            let signal=self.queries.entry(query.clone()).or_insert_with(||Signal{need:n.clone(),refs:Vec::new()});
            if signal.need!=n { signal.refs.clear();signal.need=n.clone(); }
            signal.refs.push(reference.into());
        }
        self.seen.insert(reference.into());
        Ok(n)
    }
    /// Report must originate from an independently executed assessment.
    /// The store integration reconstructs it by replay, never from model text.
    pub fn assessment_from_trusted_adapter(&mut self,scope:&str,run:&str,reference:&str,report:&Report)->Result<(),Error>{
        self.check(scope,reference)?;
        if !id(run)||report.model_calls!=0||report.baseline_correct>report.cases||report.post_correct>report.cases||
            report.transfer_improved>report.transfer_cases||report.regressions>report.cases{return Err(Error::Invalid);}
        match report.outcome{
            Outcome::ImprovedExperimental|Outcome::NeutralRollback=>{
                self.assessments.remove(run);
            }
            Outcome::RegressionRollback|Outcome::EvidenceMismatch=>{
                if !self.assessments.contains_key(run)&&self.queries.len()+self.assessments.len()>=MAX_TARGETS{return Err(Error::Limit);}
                self.assessments.insert(run.into(),(report.outcome,reference.into()));
            }
        }
        self.seen.insert(reference.into());
        Ok(())
    }
    /// Explicit acknowledgement closes the suggestion, not the underlying error.
    /// A later distinct observation may reopen it.
    pub fn acknowledge(&mut self,scope:&str,target:&Target)->Result<bool,Error>{
        if self.scope!=scope{return Err(Error::WrongScope);}
        Ok(match target{Target::Query(q)=>self.queries.remove(q).is_some(),Target::Assessment(r)=>self.assessments.remove(r).is_some()})
    }
    /// Revalidate every query against the latest matrix before ranking.
    /// A changed need must be observed anew; resolved targets are omitted.
    pub fn missions(&self,scope:&str,matrix:&Matrix)->Result<Vec<Mission>,Error>{
        if self.scope!=scope{return Err(Error::WrongScope);}
        let mut out=Vec::new();
        for (query,signal) in &self.queries{
            let current=need(matrix,scope,query).map_err(|_|Error::Query)?;
            if current!=signal.need {continue;}
            let count=signal.refs.len();
            let (action,base)=match current{
                Need::ResolveConflict=>(Action::ResolveConflict,80),
                Need::MissingConcept=>(Action::ExpandVocabulary,40),
                Need::Research if count>=2=>(Action::Research,50),
                Need::ExpandBudget=>(Action::ReviewBudget,30),
                _=>continue,
            };
            out.push(Mission{target:Target::Query(query.clone()),action,priority:base+(count.min(10) as u16),
                observations:count,evidence_refs:signal.refs.iter().rev().take(8).cloned().collect()});
        }
        for (run,(outcome,reference)) in &self.assessments{
            let (action,priority)=match outcome{
                Outcome::RegressionRollback=>(Action::ReviewRegression,100),
                Outcome::EvidenceMismatch=>(Action::ReviewEvidence,95),
                _=>continue,
            };
            out.push(Mission{target:Target::Assessment(run.clone()),action,priority,observations:1,evidence_refs:vec![reference.clone()]});
        }
        out.sort_by_key(|m|std::cmp::Reverse(m.priority));
        Ok(out)
    }
}

#[cfg(test)]
mod tests{
    use super::*;
    use crate::ontology::{Relation,Polarity};
    fn t(a:&str,b:&str)->Triple{Triple{subject:a.into(),relation:Relation::IsA,object:b.into()}}
    fn matrix()->Matrix{let mut m=Matrix::new("lab").unwrap();for c in ["a","b","c"]{m.concept("lab",c,c).unwrap();}m}
    #[test]
    fn recurring_gap_is_deduplicated_and_resolved_by_graph(){
        let mut m=matrix();let mut q=Qualia::new("lab").unwrap();let wanted=t("a","b");
        q.observe("lab",&m,&wanted,"obs1").unwrap();
        assert!(q.missions("lab",&m).unwrap().is_empty());
        assert_eq!(q.observe("lab",&m,&wanted,"obs1"),Err(Error::Duplicate));
        q.observe("lab",&m,&wanted,"obs2").unwrap();
        let missions=q.missions("lab",&m).unwrap();
        assert_eq!((missions.len(),missions[0].action,missions[0].observations),(1,Action::Research,2));
        m.propose("lab","h",wanted.clone(),Polarity::Supports,"source").unwrap();
        m.review_from_trusted_adapter("lab","h","review").unwrap();
        assert!(q.missions("lab",&m).unwrap().is_empty());
        q.observe("lab",&m,&wanted,"obs3").unwrap();
        m.revoke("lab","h").unwrap();
        q.observe("lab",&m,&wanted,"obs4").unwrap();
        assert!(q.missions("lab",&m).unwrap().is_empty());
    }
    #[test]
    fn regression_and_conflict_are_prioritized(){
        let mut m=matrix();let mut q=Qualia::new("lab").unwrap();
        for (key,p) in [("positive",Polarity::Supports),("negative",Polarity::Refutes)]{
            m.propose("lab",key,t("a","b"),p,&format!("source:{key}")).unwrap();
            m.review_from_trusted_adapter("lab",key,&format!("review:{key}")).unwrap();
        }
        q.observe("lab",&m,&t("a","b"),"obs1").unwrap();
        q.observe("lab",&m,&t("a","c"),"obs2").unwrap();
        q.observe("lab",&m,&t("a","c"),"obs3").unwrap();
        let r=Report{outcome:Outcome::RegressionRollback,baseline_correct:2,post_correct:1,cases:3,
            transfer_cases:2,transfer_improved:0,reviewed:0,regressions:1,model_calls:0};
        q.assessment_from_trusted_adapter("lab","r1","assessment:1",&r).unwrap();
        let missions=q.missions("lab",&m).unwrap();
        assert_eq!(missions.iter().map(|m|m.action).collect::<Vec<_>>(),
            vec![Action::ReviewRegression,Action::ResolveConflict,Action::Research]);
        assert!(q.acknowledge("lab",&missions[0].target).unwrap());
        assert_eq!(q.missions("lab",&m).unwrap()[0].action,Action::ResolveConflict);
        assert_eq!(q.observe("other",&m,&t("a","c"),"obs4"),Err(Error::WrongScope));
    }
}
