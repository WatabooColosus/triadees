//! Experiential ontology: a derived, scoped, typed association index.
//! No edge grants authority, asserts causation, or promotes a knowledge claim.
use crate::{crystal::{EpisodeKind,EpisodeOutcome,ExperiencedOutcome,IntegratedHistory,LivedQuery},
    ontology::{Answer,Triple}};
use std::collections::{BTreeMap,BTreeSet};

#[derive(Clone,Debug,PartialEq,Eq,PartialOrd,Ord)]
pub enum Topic { Concept(String), Neuron(String), Diagnostic(String), Model(String), EngineEvidence(String) }
#[derive(Clone,Debug,PartialEq,Eq)]
pub enum Association { ObservedTopic(Topic), RecalledTopic(String), Mission(String) }
#[derive(Clone,Debug,PartialEq,Eq)]
pub struct Edge {
    pub episode:String,
    pub evidence_ref:String,
    pub association:Association,
}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub enum Change { Unchanged, ResolvedGap, LostSupport, NewConflict, Changed, NoHistoricalResult }
#[derive(Clone,Debug,PartialEq,Eq)]
pub struct Comparison {
    pub reference:String,
    pub query:Triple,
    pub previous:ExperiencedOutcome,
    pub current:Answer,
    pub change:Change,
}
#[derive(Clone,Debug)]
pub struct ExperienceOntology {
    pub edges:Vec<Edge>,
    pub comparisons:Vec<Comparison>,
    pub focus_keys:Vec<String>,
    pub uncertain_deliveries:Vec<String>,
    pub deferred_conversations:Vec<String>,
}
fn current_outcome(a:&Answer)->ExperiencedOutcome{
    match a {
        Answer::Supported(_)=>ExperiencedOutcome::Supported,
        Answer::Refuted(_)=>ExperiencedOutcome::Refuted,
        Answer::Unknown=>ExperiencedOutcome::Unknown,
        Answer::Conflict=>ExperiencedOutcome::Conflict,
        Answer::BudgetExceeded=>ExperiencedOutcome::BudgetExceeded,
    }
}
fn change(before:ExperiencedOutcome,after:ExperiencedOutcome)->Change{
    use ExperiencedOutcome::*;
    if before==Unrecorded {Change::NoHistoricalResult}
    else if before==after {Change::Unchanged}
    else if after==Conflict {Change::NewConflict}
    else if before==Unknown&&matches!(after,Supported|Refuted){Change::ResolvedGap}
    else if matches!(before,Supported|Refuted)&&!matches!(after,Supported|Refuted){Change::LostSupport}
    else{Change::Changed}
}
/// Build a snapshot from already scoped source records and actual current
/// graph answers (same order as lived queries). Never writes to Matrix.
pub fn build(history:&IntegratedHistory,lived:&[LivedQuery],answers:Vec<Answer>,
    focus:Option<&Triple>)->Option<ExperienceOntology>{
    if history.episodes.len()>4096||lived.len()>256||answers.len()!=lived.len(){return None;}
    let index:BTreeMap<_,_>=history.episodes.iter().map(|e|(e.key.as_str(),e)).collect();
    if index.len()!=history.episodes.len(){return None;}
    let mut refs=BTreeSet::new();
    let mut comparisons=Vec::new();
    for (q,current) in lived.iter().zip(answers){
        if !refs.insert(&q.reference){return None;}
        let key=format!("query:{}",q.reference);
        let e=index.get(key.as_str())?;
        let expected=match q.outcome{
            ExperiencedOutcome::Supported=>EpisodeOutcome::Supported,
            ExperiencedOutcome::Refuted=>EpisodeOutcome::Refuted,
            ExperiencedOutcome::Unknown=>EpisodeOutcome::Unknown,
            ExperiencedOutcome::Conflict=>EpisodeOutcome::Conflict,
            ExperiencedOutcome::BudgetExceeded=>EpisodeOutcome::Budget,
            ExperiencedOutcome::Unrecorded=>EpisodeOutcome::Unrecorded,
        };
        if e.kind!=EpisodeKind::Query||e.reference!=q.reference||e.outcome!=expected
            ||e.topics!=[q.query.subject.clone(),q.query.object.clone()]||e.mission.is_some(){return None;}
        comparisons.push(Comparison{reference:q.reference.clone(),query:q.query.clone(),
            previous:q.outcome,change:change(q.outcome,current_outcome(&current)),current});
    }
    if history.episodes.iter().filter(|e|e.kind==EpisodeKind::Query).count()!=lived.len(){return None;}
    let mut edges=Vec::new();
    let mut selected=BTreeSet::new();
    let mut runs=BTreeSet::new();
    let mut uncertain_deliveries=Vec::new();
    let mut deferred_conversations=Vec::new();
    for e in &history.episodes{
        let mut seen=BTreeSet::new();
        for t in &e.topics{
            if !seen.insert(t){continue;}
            let association=match e.kind{
                EpisodeKind::MemoryReference=>Association::RecalledTopic(t.clone()),
                EpisodeKind::NeuronOperation=>Association::ObservedTopic(Topic::Neuron(t.clone())),
                EpisodeKind::Diagnostic=>Association::ObservedTopic(Topic::Diagnostic(t.clone())),
                EpisodeKind::Blood=>Association::ObservedTopic(Topic::Model(t.clone())),
                EpisodeKind::EngineEvidence=>Association::ObservedTopic(Topic::EngineEvidence(t.clone())),
                _=>Association::ObservedTopic(Topic::Concept(t.clone())),
            };
            if matches!(&association,Association::ObservedTopic(Topic::Concept(_))|Association::RecalledTopic(_))
                && focus.is_some_and(|f|t==&f.subject||t==&f.object){
                selected.insert(e.key.clone());
                if let Some(run)=&e.mission{runs.insert(run.clone());}
            }
            edges.push(Edge{episode:e.key.clone(),evidence_ref:e.reference.clone(),association});
        }
        if let Some(run)=&e.mission{
            if run.is_empty()||run.len()>128||!matches!(e.kind,EpisodeKind::Delivery|EpisodeKind::Assessment){return None;}
            edges.push(Edge{episode:e.key.clone(),evidence_ref:e.reference.clone(),association:Association::Mission(run.clone())});
        }
        if e.kind==EpisodeKind::Delivery&&e.outcome==EpisodeOutcome::Uncertain{uncertain_deliveries.push(e.key.clone());}
        if e.kind==EpisodeKind::ConversationDeferred{deferred_conversations.push(e.key.clone());}
    }
    // One explicit mission hop, not transitive similarity or causality.
    for e in &history.episodes{
        if e.mission.as_ref().is_some_and(|r|runs.contains(r)){selected.insert(e.key.clone());}
    }
    Some(ExperienceOntology{edges,comparisons,focus_keys:selected.into_iter().collect(),
        uncertain_deliveries,deferred_conversations})
}

#[cfg(test)]
mod tests{
    use super::*;
    use crate::{crystal::{Episode,fuse_history},ontology::Relation};
    fn e(key:&str,kind:EpisodeKind,outcome:EpisodeOutcome,topic:&str,mission:Option<&str>)->Episode{
        Episode{key:key.into(),reference:key.into(),kind,outcome,topics:vec![topic.into()],mission:mission.map(str::to_owned)}
    }
    #[test]
    fn namespaces_and_mission_links_preserve_provenance(){
        let t=Triple{subject:"a".into(),relation:Relation::IsA,object:"b".into()};
        let h=fuse_history(vec![
            e("delivery",EpisodeKind::Delivery,EpisodeOutcome::Delivered,"a",Some("r")),
            e("assessment",EpisodeKind::Assessment,EpisodeOutcome::Improved,"other",Some("r")),
            e("neuron",EpisodeKind::NeuronOperation,EpisodeOutcome::Observed,"a",None),
            e("memory",EpisodeKind::MemoryReference,EpisodeOutcome::RecalledOnly,"a",None)],Some(&t)).unwrap();
        let o=build(&h,&[],vec![],Some(&t)).unwrap();
        assert_eq!(o.focus_keys,vec!["assessment".to_owned(),"delivery".to_owned(),"memory".to_owned()]);
        assert!(o.edges.iter().any(|e|e.association==Association::RecalledTopic("a".into())));
        assert!(o.edges.iter().any(|e|e.association==Association::ObservedTopic(Topic::Neuron("a".into()))));
    }
    #[test]
    fn pv58_query_history_requires_matching_provenance(){
        let query=Triple{subject:"a".into(),relation:Relation::IsA,object:"b".into()};
        let lived=vec![LivedQuery{reference:"r1".into(),query:query.clone(),outcome:ExperiencedOutcome::Unknown}];
        let entry=Episode{key:"query:r1".into(),reference:"r1".into(),kind:EpisodeKind::Query,
            outcome:EpisodeOutcome::Unknown,topics:vec!["a".into(),"b".into()],mission:None};
        let h=fuse_history(vec![entry.clone()],Some(&query)).unwrap();
        assert!(build(&h,&lived,vec![Answer::Unknown],Some(&query)).is_some());
        let mut wrong=entry.clone();wrong.outcome=EpisodeOutcome::Supported;
        let h=fuse_history(vec![wrong],Some(&query)).unwrap();
        assert!(build(&h,&lived,vec![Answer::Unknown],Some(&query)).is_none());
        let mut wrong=entry.clone();wrong.topics[1]="c".into();
        let h=fuse_history(vec![wrong],Some(&query)).unwrap();
        assert!(build(&h,&lived,vec![Answer::Unknown],Some(&query)).is_none());
        let mut extra=entry.clone();extra.key="query:r2".into();extra.reference="r2".into();
        let h=fuse_history(vec![entry,extra],Some(&query)).unwrap();
        assert!(build(&h,&lived,vec![Answer::Unknown],Some(&query)).is_none());
    }
    #[test]
    fn historical_answer_is_not_current_truth(){
        assert_eq!(change(ExperiencedOutcome::Unknown,ExperiencedOutcome::Supported),Change::ResolvedGap);
        assert_eq!(change(ExperiencedOutcome::Supported,ExperiencedOutcome::Unknown),Change::LostSupport);
        assert_eq!(change(ExperiencedOutcome::Supported,ExperiencedOutcome::Conflict),Change::NewConflict);
        assert_eq!(change(ExperiencedOutcome::Unrecorded,ExperiencedOutcome::Supported),Change::NoHistoricalResult);
    }
}
