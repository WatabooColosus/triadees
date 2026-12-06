//! Scoped experimental ontology event store. Replays assessment, not just scores.
//! A trusted lab caller supplies seed and assessment evidence; no auth boundary.
use crate::{Error, Result};
use rusqlite::{params, Connection, TransactionBehavior};
use std::{collections::BTreeMap, path::Path, time::Duration};
use triade_core::{creator::propose_batch, ontology::{Matrix, Triple, Relation, Polarity, Answer},
    ontology_qualia::{Qualia, Mission}, packet::{Envelope, Binding, Organ}, trainer::{assess, Case, Expected, IndependentEvidence, Report}};

const APP_ID:i32=0x54524f4e;
const MAX_EVENTS:i64=512;
const SCHEMA:&str="
CREATE TABLE scope_meta(id INTEGER PRIMARY KEY CHECK(id=1), scope TEXT NOT NULL);
CREATE TABLE events(
    seq INTEGER PRIMARY KEY CHECK(seq BETWEEN 1 AND 512),
    kind TEXT NOT NULL CHECK(kind IN ('seed','proposal','assessment','revocation')),
    run TEXT NOT NULL, source TEXT NOT NULL, time_ms INTEGER NOT NULL CHECK(time_ms>0),
    raw TEXT NOT NULL CHECK(length(CAST(raw AS BLOB))<=16384),
    aux TEXT NOT NULL CHECK(length(CAST(aux AS BLOB))<=16384),
    receipt TEXT NOT NULL CHECK(length(receipt)<=1024)
);
";
fn invalid<T>(_:T)->Error{Error::InvalidInput}
fn id(s:&str)->bool{!s.is_empty()&&s.len()<=128&&s.bytes().all(|b|b.is_ascii_alphanumeric()||matches!(b,b':'|b'.'|b'_'|b'-'))}
fn relation(r:Relation)->&'static str{match r{Relation::IsA=>"is-a",Relation::InstanceOf=>"instance-of",Relation::RelatedTo=>"related-to"}}
fn polarity(p:Polarity)->&'static str{match p{Polarity::Supports=>"supports",Polarity::Refutes=>"refutes"}}
fn expected(e:Expected)->&'static str{match e{Expected::Supported=>"supported",Expected::Refuted=>"refuted",Expected::Unknown=>"unknown"}}
fn triple(a:&str,r:&str,b:&str)->Result<Triple>{
    if !id(a)||!id(b){return Err(Error::InvalidInput);}
    Ok(Triple{subject:a.into(),object:b.into(),relation:match r{"is-a"=>Relation::IsA,"instance-of"=>Relation::InstanceOf,"related-to"=>Relation::RelatedTo,_=>return Err(Error::InvalidInput)}})
}
fn pol(s:&str)->Result<Polarity>{match s{"supports"=>Ok(Polarity::Supports),"refutes"=>Ok(Polarity::Refutes),_=>Err(Error::InvalidInput)}}
fn exp(s:&str)->Result<Expected>{match s{"supported"=>Ok(Expected::Supported),"refuted"=>Ok(Expected::Refuted),"unknown"=>Ok(Expected::Unknown),_=>Err(Error::InvalidInput)}}
fn report(r:&Report)->String{format!("{:?}:{}/{}/{}:transfer={}/{}:reviewed={}:regressions={}:model_calls={}",r.outcome,r.baseline_correct,r.post_correct,r.cases,r.transfer_improved,r.transfer_cases,r.reviewed,r.regressions,r.model_calls)}
struct Event{kind:String,run:String,source:String,time:i64,raw:String,aux:String}
struct State{matrix:Matrix,pending:BTreeMap<String,Envelope>,last_time:i64, assessments:Vec<(String,i64,Report)>}
impl State{
    fn new(scope:&str)->Result<Self>{Ok(Self{matrix:Matrix::new(scope).map_err(invalid)?,pending:BTreeMap::new(),last_time:0,assessments:Vec::new()})}
    fn apply(&mut self,scope:&str,e:&Event)->Result<String>{
        if !id(&e.run)||!id(&e.source)||e.time<=0||e.time<self.last_time||e.raw.len()>16384||e.aux.len()>16384{return Err(Error::InvalidInput);}
        let receipt=match e.kind.as_str(){
            // Only a trusted bootstrap adapter may supply reviewed seed facts.
            "seed"=>{
                let f:Vec<_>=e.raw.split('\t').collect();
                let [a,r,b,p,review]=f.as_slice() else{return Err(Error::InvalidInput);};
                if !e.aux.is_empty()||!id(review)||*review==e.source{return Err(Error::InvalidInput);}
                let t=triple(a,r,b)?;
                for key in [*a,*b]{
                    match self.matrix.concept(scope,key,key){Ok(())|Err(triade_core::ontology::Error::Duplicate)=>{},Err(_)=>return Err(Error::InvalidInput)}
                }
                self.matrix.propose(scope,&e.run,t,pol(p)?,&e.source).map_err(invalid)?;
                self.matrix.review_from_trusted_adapter(scope,&e.run,review).map_err(invalid)?;
                "seed_reviewed".into()
            }
            "proposal"=>{
                if !e.aux.is_empty()||self.pending.contains_key(&e.run){return Err(Error::Conflict);}
                let b=propose_batch(&mut self.matrix,scope,&e.run,&e.source,e.time as u64,&e.raw).map_err(invalid)?;
                if let Some(h)=b.handoff{self.pending.insert(e.run.clone(),h);}
                format!("proposed={}:concepts={}:duplicates={}",b.proposed_ids.len(),b.concepts_added,b.duplicates)
            }
            "assessment"=>{
                let h=self.pending.get(&e.run).ok_or(Error::Conflict)?;
                if e.time as u64<=h.created_at_ms||e.source!="trusted-assessment"{return Err(Error::InvalidInput);}
                let mut evidence=Vec::new();
                for line in e.raw.lines(){
                    let f:Vec<_>=line.split('\t').collect();
                    let [key,a,r,b,p,reference]=f.as_slice() else{return Err(Error::InvalidInput);};
                    evidence.push(IndependentEvidence{claim_id:(*key).into(),triple:triple(a,r,b)?,polarity:pol(p)?,reference:(*reference).into()});
                }
                let mut cases=Vec::new();
                for line in e.aux.lines(){
                    let f:Vec<_>=line.split('\t').collect();
                    let [key,a,r,b,expect]=f.as_slice() else{return Err(Error::InvalidInput);};
                    cases.push(Case{id:(*key).into(),query:triple(a,r,b)?,expected:exp(expect)?});
                }
                let r=assess(&mut self.matrix,&Binding{scope,run_id:&e.run,producer:Organ::Creator,receiver:Organ::Trainer,now_ms:e.time as u64},h,&evidence,&cases).map_err(invalid)?;
                self.pending.remove(&e.run);
                let receipt=report(&r);
                self.assessments.push((e.run.clone(),e.time,r));
                receipt
            }
            "revocation"=>{
                if !id(&e.raw)||!e.aux.is_empty(){return Err(Error::InvalidInput);}
                self.matrix.revoke(scope,&e.raw).map_err(invalid)?;
                "revoked".into()
            }
            _=>return Err(Error::InvalidInput),
        };
        self.last_time=e.time;
        Ok(receipt)
    }
}
fn replay(conn:&Connection,scope:&str)->Result<(State,i64)>{
    let mut state=State::new(scope)?;
    let mut stmt=conn.prepare("SELECT seq,kind,run,source,time_ms,raw,aux,receipt FROM events ORDER BY seq LIMIT 513")?;
    let mut rows=stmt.query([])?;
    let mut seq=0;
    while let Some(r)=rows.next()?{
        seq+=1;
        if seq>MAX_EVENTS||r.get::<_,i64>(0)?!=seq{return Err(Error::Conflict);}
        let e=Event{kind:r.get(1)?,run:r.get(2)?,source:r.get(3)?,time:r.get(4)?,raw:r.get(5)?,aux:r.get(6)?};
        let saved:String=r.get(7)?;
        if state.apply(scope,&e)?!=saved{return Err(Error::Conflict);}
    }
    Ok((state,seq))
}
/// Owned, validated read snapshot for one cognitive frame. Never cached
/// across frames or writes; all three views use the same replay.
pub(crate) struct FrameOntology {state:State,scope:String}
impl FrameOntology {
    pub(crate) fn assessment_entries(&self)->&[(String,i64,Report)]{&self.state.assessments}
    pub(crate) fn current_answers(&self,queries:&[Triple])->Result<Vec<Answer>>{
        if queries.len()>256{return Err(Error::InvalidInput);}
        queries.iter().map(|q|self.state.matrix.query(&self.scope,q).map_err(invalid)).collect()
    }
    pub(crate) fn qualia_missions(&self,observations:&[(String,Triple)])->Result<Vec<Mission>>{
        if observations.len()>256{return Err(Error::InvalidInput);}
        let mut q=Qualia::new(&self.scope).map_err(invalid)?;
        for (reference,query) in observations{
            q.observe(&self.scope,&self.state.matrix,query,reference).map_err(invalid)?;
        }
        for (index,(run,_,report)) in self.state.assessments.iter().enumerate(){
            q.assessment_from_trusted_adapter(&self.scope,run,&format!("assessment:{index}"),report).map_err(invalid)?;
        }
        q.missions(&self.scope,&self.state.matrix).map_err(invalid)
    }
}
pub struct OntologyStore{conn:Connection,scope:String}
impl OntologyStore{
    pub fn open(path:&Path,scope:&str)->Result<Self>{
        if !id(scope){return Err(Error::InvalidInput);}
        let mut conn=Connection::open(path)?;
        conn.busy_timeout(Duration::from_secs(5))?;
        let tx=conn.transaction_with_behavior(TransactionBehavior::Immediate)?;
        let app:i32=tx.query_row("PRAGMA application_id",[],|r|r.get(0))?;
        let version:i32=tx.query_row("PRAGMA user_version",[],|r|r.get(0))?;
        let count:i64=tx.query_row("SELECT count(*) FROM sqlite_schema WHERE name NOT LIKE 'sqlite_%'",[],|r|r.get(0))?;
        if app==0&&version==0&&count==0{
            tx.pragma_update(None,"application_id",APP_ID)?;
            tx.pragma_update(None,"user_version",1)?;
            tx.execute_batch(SCHEMA)?;
            tx.execute("INSERT INTO scope_meta VALUES(1,?1)",[scope])?;
        }else if app!=APP_ID||version!=1{return Err(Error::ForeignDatabase);}
        let saved:String=tx.query_row("SELECT scope FROM scope_meta WHERE id=1",[],|r|r.get(0))?;
        if saved!=scope{return Err(Error::NotOwner);}
        replay(&tx,scope)?;
        tx.commit()?;
        conn.pragma_update(None,"journal_mode","WAL")?;
        conn.pragma_update(None,"synchronous","FULL")?;
        Ok(Self{conn,scope:scope.into()})
    }
    fn append(&mut self,e:Event)->Result<String>{
        let tx=self.conn.transaction_with_behavior(TransactionBehavior::Immediate)?;
        let (mut state,seq)=replay(&tx,&self.scope)?;
        if seq>=MAX_EVENTS{return Err(Error::Conflict);}
        let receipt=state.apply(&self.scope,&e)?;
        tx.execute("INSERT INTO events VALUES(?1,?2,?3,?4,?5,?6,?7,?8)",params![seq+1,e.kind,e.run,e.source,e.time,e.raw,e.aux,receipt])?;
        tx.commit()?;
        Ok(receipt)
    }
    pub fn seed_from_trusted_adapter(&mut self,key:&str,t:&Triple,p:Polarity,source:&str,review:&str,time:i64)->Result<String>{
        if !id(&t.subject)||!id(&t.object)||!id(review){return Err(Error::InvalidInput);}
        self.append(Event{kind:"seed".into(),run:key.into(),source:source.into(),time,
            raw:format!("{}\t{}\t{}\t{}\t{}",t.subject,relation(t.relation),t.object,polarity(p),review),aux:String::new()})
    }
    pub fn propose(&mut self,run:&str,source:&str,time:i64,raw:&str)->Result<String>{
        self.append(Event{kind:"proposal".into(),run:run.into(),source:source.into(),time,raw:raw.into(),aux:String::new()})
    }
    pub fn assess_from_trusted_adapter(&mut self,run:&str,time:i64,evidence:&[IndependentEvidence],cases:&[Case])->Result<String>{
        if evidence.len()>16||cases.len()>32{return Err(Error::InvalidInput);}
        let mut raw=Vec::new();
        for e in evidence{
            if ![&e.claim_id,&e.triple.subject,&e.triple.object,&e.reference].iter().all(|s|id(s)){return Err(Error::InvalidInput);}
            raw.push(format!("{}\t{}\t{}\t{}\t{}\t{}",e.claim_id,e.triple.subject,relation(e.triple.relation),e.triple.object,polarity(e.polarity),e.reference));
        }
        let mut aux=Vec::new();
        for c in cases{
            if ![&c.id,&c.query.subject,&c.query.object].iter().all(|s|id(s)){return Err(Error::InvalidInput);}
            aux.push(format!("{}\t{}\t{}\t{}\t{}",c.id,c.query.subject,relation(c.query.relation),c.query.object,expected(c.expected)));
        }
        self.append(Event{kind:"assessment".into(),run:run.into(),source:"trusted-assessment".into(),time,raw:raw.join("\n"),aux:aux.join("\n")})
    }
    pub fn revoke(&mut self,run:&str,key:&str,reason_ref:&str,time:i64)->Result<String>{
        self.append(Event{kind:"revocation".into(),run:run.into(),source:reason_ref.into(),time,raw:key.into(),aux:String::new()})
    }
    pub fn query(&self,t:&Triple)->Result<Answer>{
        replay(&self.conn,&self.scope)?.0.matrix.query(&self.scope,t).map_err(invalid)
    }
    /// Read-only snapshot: reconstruct graph and assessments from SQLite,
    /// then classify trusted observations. No journal mutation or task dispatch.
    pub fn interpret(&self,input:&str)->Result<triade_core::semantic::Interpretation>{
        let (state,_)=replay(&self.conn,&self.scope)?;
        triade_core::semantic::interpret(&state.matrix,&self.scope,input).map_err(invalid)
    }
    /// Symbolic-only laboratory batch. No model inventory or telemetry supplied,
    /// so the hybrid path cannot authorize a native call.
    pub(crate) fn hybrid_answer<F>(&self,input:&str,planner:&mut triade_core::adaptive::Planner,admission:&triade_core::hybrid::Admission,generate:F)->Result<triade_core::hybrid::ResultRecord>
    where F:FnOnce(&str,&str,u32)->std::result::Result<String,()>{
        let (state,_)=replay(&self.conn,&self.scope)?;
        triade_core::hybrid::answer(&state.matrix,&self.scope,input,planner,admission,generate).map_err(invalid)
    }
    pub fn symbolic_batch(&self, inputs:&[String], authorized:bool)->Result<Vec<triade_core::hybrid::ResultRecord>>{
        use triade_core::{adaptive::{Planner,Residency},hybrid::{answer,Admission},model_router::Inventory};
        if inputs.is_empty()||inputs.len()>64{return Err(Error::InvalidInput);}
        let (state,_)=replay(&self.conn,&self.scope)?;
        let mut planner=Planner::default();
        let admission=Admission{now_ms:0,sample:None,inventory:Inventory::default(),
            residency:Residency::Unknown,authorized,cpu_verified:false};
        inputs.iter().map(|input|answer(&state.matrix,&self.scope,input,&mut planner,&admission,
            |_,_,_|Err(())).map_err(invalid)).collect()
    }
    pub(crate) fn frame_ontology(&self)->Result<FrameOntology>{
        let (state,_)=replay(&self.conn,&self.scope)?;
        Ok(FrameOntology{state,scope:self.scope.clone()})
    }
    pub fn qualia_missions(&self, observations:&[(String,Triple)])->Result<Vec<Mission>>{
        if observations.len()>256{return Err(Error::InvalidInput);}
        let (state,_)=replay(&self.conn,&self.scope)?;
        let mut q=Qualia::new(&self.scope).map_err(invalid)?;
        for (reference,query) in observations {
            q.observe(&self.scope,&state.matrix,query,reference).map_err(invalid)?;
        }
        for (index,(run,_,report)) in state.assessments.iter().enumerate(){
            q.assessment_from_trusted_adapter(&self.scope,run,&format!("assessment:{index}"),report).map_err(invalid)?;
        }
        q.missions(&self.scope,&state.matrix).map_err(invalid)
    }
    pub(crate) fn current_answers(&self,queries:&[Triple])->Result<Vec<Answer>>{
        if queries.len()>256{return Err(Error::InvalidInput);}
        let (state,_)=replay(&self.conn,&self.scope)?;
        queries.iter().map(|q|state.matrix.query(&self.scope,q).map_err(invalid)).collect()
    }
    pub(crate) fn assessment_entries(&self)->Result<Vec<(String,i64,Report)>>{
        Ok(replay(&self.conn,&self.scope)?.0.assessments)
    }
    pub(crate) fn assessment_reports(&self)->Result<Vec<Report>>{
        let (state,_)=replay(&self.conn,&self.scope)?;
        Ok(state.assessments.into_iter().map(|(_,_,r)|r).collect())
    }
    pub(crate) fn pending_handoff(&self,run:&str)->Result<Option<Envelope>>{
        let (state,_)=replay(&self.conn,&self.scope)?;
        Ok(state.pending.get(run).cloned())
    }
    pub(crate) fn last_event_time(&self)->Result<i64>{Ok(replay(&self.conn,&self.scope)?.0.last_time)}
    pub fn event_count(&self)->Result<i64>{Ok(replay(&self.conn,&self.scope)?.1)}
    pub fn integrity(&self)->Result<String>{Ok(self.conn.query_row("PRAGMA integrity_check",[],|r|r.get(0))?)}
}

// Bounded H13.80 synthetic certification adapter.
pub mod hybrid_certification;
