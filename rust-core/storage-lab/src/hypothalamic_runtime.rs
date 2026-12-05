//! Owned subsystem inside Central. Crystal synthesizes lived and recalled
//! experiences; ontology structures knowledge; Qualia proposes needs.
//! This adapter has no scheduler, grants or authority over neurons.
use crate::{Error,Result,ontology_store::OntologyStore};
use std::path::Path;
use triade_core::adaptive_qualia::{self,Adaptation};
use triade_core::experience_ontology::{self,ExperienceOntology};
use triade_core::{crystal::{ExperienceFusion,LivedQuery,fuse_experiences,Episode,EpisodeKind,EpisodeOutcome,IntegratedHistory,fuse_history,ExperiencedOutcome},hybrid::ResultRecord,
    ontology::{Triple,Polarity},ontology_qualia::Mission,packet::Envelope,trainer::{IndependentEvidence,Case}};
pub struct CognitiveFrame {
    pub crystal:ExperienceFusion,
    pub needs:Vec<Mission>,
    pub history:IntegratedHistory,
    pub experiential_ontology:ExperienceOntology,
    pub adaptation:Adaptation,
}
pub(crate) struct HypothalamicRuntime{ontology:OntologyStore}
impl HypothalamicRuntime{
    pub(crate) fn open(path:&Path,scope:&str)->Result<Self>{Ok(Self{ontology:OntologyStore::open(path,scope)?})}
    pub(crate) fn hybrid_answer<F>(&self,input:&str,planner:&mut triade_core::adaptive::Planner,admission:&triade_core::hybrid::Admission,generate:F)->Result<ResultRecord>
    where F:FnOnce(&str,&str,u32)->std::result::Result<String,()>{
        self.ontology.hybrid_answer(input,planner,admission,generate)
    }
    pub(crate) fn query(&self,input:&str)->Result<ResultRecord>{
        self.ontology.symbolic_batch(&[input.into()],true)?.pop().ok_or(Error::Conflict)
    }
    pub(crate) fn integrate(&self,lived:Vec<LivedQuery>,mut episodes:Vec<Episode>,focus:Option<&Triple>)->Result<CognitiveFrame>{
        let ontology=self.ontology.frame_ontology()?;
        let entries=ontology.assessment_entries();
        for (index,(run,_,r)) in entries.iter().enumerate(){
            episodes.push(Episode{key:format!("assessment:{index}"),reference:run.clone(),kind:EpisodeKind::Assessment,
                outcome:if r.outcome==triade_core::trainer::Outcome::ImprovedExperimental{EpisodeOutcome::Improved}else{EpisodeOutcome::RolledBack},topics:vec![],mission:Some(run.clone())});
        }
        let assessments:Vec<_>=entries.iter().map(|(_,_,r)|r.clone()).collect();
        for e in &lived{
            let outcome=match e.outcome{
                ExperiencedOutcome::Supported=>EpisodeOutcome::Supported,ExperiencedOutcome::Refuted=>EpisodeOutcome::Refuted,
                ExperiencedOutcome::Unknown=>EpisodeOutcome::Unknown,ExperiencedOutcome::Conflict=>EpisodeOutcome::Conflict,
                ExperiencedOutcome::BudgetExceeded=>EpisodeOutcome::Budget,ExperiencedOutcome::Unrecorded=>EpisodeOutcome::Unrecorded};
            episodes.push(Episode{key:format!("query:{}",e.reference),reference:e.reference.clone(),kind:EpisodeKind::Query,outcome,
                topics:vec![e.query.subject.clone(),e.query.object.clone()],mission:None});
        }
        let history=fuse_history(episodes,focus).ok_or(Error::InvalidInput)?;
        let queries:Vec<_>=lived.iter().map(|q|q.query.clone()).collect();
        let answers=ontology.current_answers(&queries)?;
        let experiential_ontology=experience_ontology::build(&history,&lived,answers,focus).ok_or(Error::InvalidInput)?;
        let adaptation=adaptive_qualia::interpret(&history,&experiential_ontology).ok_or(Error::InvalidInput)?;
        let crystal=fuse_experiences(lived,&assessments,focus).ok_or(Error::InvalidInput)?;
        let observations:Vec<_>=crystal.lived.iter().map(|e|(e.reference.clone(),e.query.clone())).collect();
        // Qualia receives the fused experience inventory and checks its needs
        // against CURRENT ontology, not the recorded historical answer.
        let needs=ontology.qualia_missions(&observations)?;
        Ok(CognitiveFrame{crystal,needs,history,experiential_ontology,adaptation})
    }
    pub(crate) fn seed_from_trusted_adapter(&mut self,key:&str,t:&Triple,p:Polarity,source:&str,review:&str,time:i64)->Result<String>{
        self.ontology.seed_from_trusted_adapter(key,t,p,source,review,time)
    }
    pub(crate) fn propose(&mut self,run:&str,source:&str,time:i64,raw:&str)->Result<String>{self.ontology.propose(run,source,time,raw)}
    pub(crate) fn pending_handoff(&self,run:&str)->Result<Option<Envelope>>{self.ontology.pending_handoff(run)}
    pub(crate) fn assess_from_trusted_adapter(&mut self,run:&str,time:i64,e:&[IndependentEvidence],c:&[Case])->Result<String>{
        self.ontology.assess_from_trusted_adapter(run,time,e,c)
    }
    pub(crate) fn revoke_review(&mut self,run:&str,key:&str,reason:&str,time:i64)->Result<String>{
        self.ontology.revoke(run,key,reason,time)
    }
    pub(crate) fn last_event_time(&self)->Result<i64>{self.ontology.last_event_time()}
    pub(crate) fn integrity(&self)->Result<String>{self.ontology.integrity()}
}
