//! Functional interpretation of Crystal's experience inventory and current
//! ontology. Advisory outputs only; no autonomous effects or subjective feeling.
use crate::{crystal::{IntegratedHistory,EpisodeKind,EpisodeOutcome,ExperiencedOutcome},
    experience_ontology::{ExperienceOntology,Change},hypothalamus::Pv14,
    ontology::{Triple,Answer}};
use std::collections::{BTreeMap,BTreeSet};

#[derive(Clone,Copy,Debug,PartialEq,Eq,PartialOrd,Ord)]
pub enum Action{ReconcileDelivery,ReviewKnowledge,ImproveInterpretation,ReconcileBlood,ReviewEngineEvidence}
#[derive(Clone,Debug,PartialEq,Eq,PartialOrd,Ord)]
pub enum Target{Mission(String),Knowledge(Triple),Interpreter,BloodCall(String),EngineReceipt(String)}
#[derive(Clone,Debug,PartialEq,Eq)]
pub struct Advice{
    pub action:Action,pub target:Target,pub priority:u16,pub evidence_keys:Vec<String>,
}
#[derive(Clone,Debug)]
pub struct Adaptation{
    pub advice:Vec<Advice>,
    pub resolved_observations:usize,
    pub resolved_targets:usize,
    pub unsupported_targets:usize,
    pub pv14:Pv14,
}
impl Adaptation{
    pub fn requires_review(&self,query:&Triple)->bool{
        self.advice.iter().any(|a|a.action==Action::ReviewKnowledge&&a.target==Target::Knowledge(query.clone()))
    }
}
/// Deterministic snapshot, never accumulates a score merely by being read.
/// PV14 values are proposed functional regulation weights, not measured moods.
/// Only humility, patience and diligence are adjusted in this initial policy;
/// other independent axes remain at the existing neutral default.
pub fn interpret(history:&IntegratedHistory,graph:&ExperienceOntology)->Option<Adaptation>{
    if history.episodes.len()>4096||graph.comparisons.len()>256{return None;}
    let index:BTreeMap<_,_>=history.episodes.iter().map(|e|(e.key.as_str(),e)).collect();
    if index.len()!=history.episodes.len(){return None;}
    let mut advice:BTreeMap<(Action,Target),(u16,BTreeSet<String>)>=BTreeMap::new();
    let mut add=|action,target,priority,key:String|{
        let entry=advice.entry((action,target)).or_insert_with(||(priority,BTreeSet::new()));
        entry.0=entry.0.max(priority);entry.1.insert(key);
    };
    let mut resolved=BTreeSet::new();let mut unsupported=BTreeSet::new();let mut resolved_observations=0;
    let mut seen=BTreeSet::new();
    for c in &graph.comparisons{
        let key=format!("query:{}",c.reference);
        let e=index.get(key.as_str())?;
        if e.kind!=EpisodeKind::Query||e.reference!=c.reference||!seen.insert(key.clone()){return None;}
        if c.change==Change::ResolvedGap{resolved_observations+=1;resolved.insert(c.query.clone());}
        if matches!(&c.current,Answer::Unknown|Answer::Conflict|Answer::BudgetExceeded){unsupported.insert(c.query.clone());}
        let polarity_flip=matches!((c.previous,&c.current),
            (ExperiencedOutcome::Supported,Answer::Refuted(_))|(ExperiencedOutcome::Refuted,Answer::Supported(_)));
        if matches!(c.change,Change::LostSupport|Change::NewConflict)||polarity_flip||matches!(&c.current,Answer::Conflict){
            add(Action::ReviewKnowledge,Target::Knowledge(c.query.clone()),if matches!(&c.current,Answer::Conflict){95}else{90},key);
        }
    }
    for key in &graph.uncertain_deliveries{
        let e=index.get(key.as_str())?;
        if e.kind!=EpisodeKind::Delivery||e.outcome!=EpisodeOutcome::Uncertain{return None;}
        add(Action::ReconcileDelivery,Target::Mission(e.mission.clone()?),100,key.clone());
    }
    for e in &history.episodes{
        if e.kind==EpisodeKind::Blood&&e.outcome==EpisodeOutcome::Uncertain{
            add(Action::ReconcileBlood,Target::BloodCall(e.reference.clone()),100,e.key.clone());
        }
    }
    // Historical diagnostic advice only: review the specific evidence
    // receipt, never infer current driver compatibility from an old event.
    for e in &history.episodes{
        if e.kind==EpisodeKind::EngineEvidence&&matches!(e.outcome,EpisodeOutcome::Uncertain|EpisodeOutcome::RejectedOutput|EpisodeOutcome::Blocked){
            add(Action::ReviewEngineEvidence,Target::EngineReceipt(e.reference.clone()),80,e.key.clone());
        }
    }
    let mut deferred=BTreeSet::new();
    for key in &graph.deferred_conversations{
        let e=index.get(key.as_str())?;
        if e.kind!=EpisodeKind::ConversationDeferred||e.outcome!=EpisodeOutcome::Deferred{return None;}
        deferred.insert(key.clone());
    }
    if deferred.len()>=2{
        for key in deferred{add(Action::ImproveInterpretation,Target::Interpreter,60,key);}
    }
    let mut advice:Vec<_>=advice.into_iter().map(|((action,target),(priority,keys))|
        Advice{action,target,priority,evidence_keys:keys.into_iter().collect()}).collect();
    advice.sort_by(|a,b|b.priority.cmp(&a.priority).then_with(||a.target.cmp(&b.target)));
    let pressure=unsupported.len().min(5) as f64;
    let pending=advice.iter().filter(|a|matches!(a.action,Action::ReconcileDelivery|Action::ReconcileBlood)).count().min(5) as f64;
    let review=advice.iter().filter(|a|a.action==Action::ReviewKnowledge).count().min(5) as f64;
    let mut pv14=Pv14::default();
    pv14.set("humildad",0.5+0.05*pressure);
    pv14.set("paciencia",0.5+0.05*pending);
    pv14.set("diligencia",0.5+0.05*review);
    Some(Adaptation{advice,resolved_observations,resolved_targets:resolved.len(),unsupported_targets:unsupported.len(),pv14})
}

/// Hardware advice is a separate, transient observation, not a permission
/// grant, learned fact, or proof that an inference engine ran.
#[derive(Clone,Copy,Debug)]
pub struct HardwareObservation {
    pub vulkan_declared:bool,pub overlay_granted:bool,pub notifications_granted:bool,
    pub battery_exempt:bool,pub network_validated:bool,pub secure_device:bool,
}
/// Eight compiled software opportunities. Observed resolvability is
/// not permission to inspect data, execute a task or grant access.
pub const SYSTEM_TOOLS_MASK:u32=255;
pub fn software_opportunities(observed:u32)->Option<u32>{
    if observed&!SYSTEM_TOOLS_MASK!=0{return None;}
    Some(observed)
}
/// Stable bit projection for the Android lab. No automatic execution.
pub fn hardware_advice(o:HardwareObservation)->u32{
    let mut advice=0;
    if o.vulkan_declared{advice|=1;} // request actual compute/inference evidence
    if !o.overlay_granted{advice|=2;} // optional presence permission
    if !o.notifications_granted{advice|=4;}
    if !o.battery_exempt{advice|=8;} // explain policy, never override
    if !o.network_validated{advice|=16;} // prefer offline
    if !o.secure_device{advice|=32;} // protect access
    advice
}

#[cfg(test)]
mod hardware_tests{
    use super::*;
    #[test]
    fn declaration_is_only_advice_and_missing_permissions_are_not_grants(){
        let o=HardwareObservation{vulkan_declared:true,overlay_granted:false,notifications_granted:false,battery_exempt:false,network_validated:false,secure_device:true};
        assert_eq!(hardware_advice(o),31);
        assert_eq!(hardware_advice(HardwareObservation{vulkan_declared:false,overlay_granted:true,notifications_granted:true,battery_exempt:true,network_validated:true,secure_device:true}),0);
    }
}

#[cfg(test)]
mod tests{
    use super::*;
    use crate::{crystal::{Episode,LivedQuery,fuse_history},experience_ontology::build,ontology::Relation};
    #[test]
    fn changed_knowledge_is_grouped_by_target_and_recall_is_not_evidence(){
        let t=Triple{subject:"a".into(),relation:Relation::IsA,object:"b".into()};
        let lived:Vec<_>=["q1","q2"].into_iter().map(|reference|LivedQuery{reference:reference.into(),query:t.clone(),outcome:ExperiencedOutcome::Supported}).collect();
        let mut episodes:Vec<_>=lived.iter().map(|q|Episode{key:format!("query:{}",q.reference),reference:q.reference.clone(),kind:EpisodeKind::Query,outcome:EpisodeOutcome::Supported,topics:vec!["a".into(),"b".into()],mission:None}).collect();
        episodes.push(Episode{key:"memory:1".into(),reference:"1".into(),kind:EpisodeKind::MemoryReference,outcome:EpisodeOutcome::RecalledOnly,topics:vec!["a".into()],mission:None});
        let h=fuse_history(episodes,Some(&t)).unwrap();
        let g=build(&h,&lived,vec![Answer::Unknown,Answer::Unknown],Some(&t)).unwrap();
        let a=interpret(&h,&g).unwrap();
        assert_eq!(a.advice.len(),1);assert!(a.requires_review(&t));
        assert_eq!(a.advice[0].evidence_keys,vec!["query:q1".to_owned(),"query:q2".to_owned()]);
        assert_eq!(a.unsupported_targets,1);
        assert_eq!(a.pv14.get("humildad"),Some(0.55));
        assert_eq!(a.pv14.get("orgullo"),Some(0.5));
    }
}
