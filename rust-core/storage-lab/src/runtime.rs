//! Single scoped laboratory facade. Trusted adapter flags are not authentication.
//! Cooperating callers only; no production data or automatic model execution.
use crate::{Error,Result,Store,life::Ledger,physiology::Journal,hypothalamic_runtime::{HypothalamicRuntime,CognitiveFrame}};
use crate::neuron_registry::{self,GovernanceGrant,Neuron};
use triade_core::governance::Effect;
use rusqlite::{params,Connection,TransactionBehavior,OptionalExtension};
use std::{path::Path,time::Duration};
use triade_core::{adaptive::Planner,hybrid::{ResultRecord,ResultKind},ontology::{Triple,Relation,Polarity,Answer},crystal::{LivedQuery,ExperiencedOutcome,Episode,EpisodeKind,EpisodeOutcome},
    ontology_qualia::{Mission,Target,Action},trainer::{IndependentEvidence,Case}};

const APP_ID:i32=0x5452554e;
const BLOOD_SCHEMA:&str="CREATE TABLE blood_calls(ref TEXT PRIMARY KEY,state TEXT NOT NULL CHECK(state IN ('intent','finished','uncertain')),outcome TEXT);";
const EXPERIENCE_SCHEMA:&str="
CREATE TABLE deferred_conversations(ref TEXT PRIMARY KEY);
CREATE TABLE recalled_memory(ref TEXT PRIMARY KEY, topic TEXT NOT NULL);
";
const SCHEMA:&str="
CREATE TABLE runtime_meta(id INTEGER PRIMARY KEY CHECK(id=1), scope TEXT NOT NULL);
CREATE TABLE observations(ref TEXT PRIMARY KEY, subject TEXT NOT NULL, relation TEXT NOT NULL, object TEXT NOT NULL, outcome TEXT NOT NULL DEFAULT 'unrecorded');
CREATE TABLE lessons(run TEXT PRIMARY KEY, subject TEXT NOT NULL, relation TEXT NOT NULL, object TEXT NOT NULL,
 state TEXT NOT NULL CHECK(state IN ('intent','proposed','assessment_intent','reviewed','rejected','uncertain')),
 receipt TEXT);
CREATE TABLE neural_messages(
 run TEXT NOT NULL, kind TEXT NOT NULL CHECK(kind IN ('learning_need','competency_proposal')),
 subject TEXT NOT NULL, relation TEXT NOT NULL, object TEXT NOT NULL, reference TEXT NOT NULL,
 state TEXT NOT NULL CHECK(state IN ('pending','delivering','delivered','uncertain')),
 PRIMARY KEY(run,kind)
);
CREATE UNIQUE INDEX one_pending_need ON neural_messages(subject,relation,object)
 WHERE kind='learning_need' AND state IN ('pending','delivering','uncertain');
CREATE UNIQUE INDEX lesson_inflight ON lessons(subject,relation,object)
 WHERE state IN ('intent','proposed','assessment_intent','uncertain');
";
fn valid(s:&str)->bool{!s.is_empty()&&s.len()<=96&&s.bytes().all(|b|b.is_ascii_alphanumeric()||matches!(b,b':'|b'.'|b'_'|b'-'))}
fn rel(r:Relation)->&'static str{match r{Relation::IsA=>"is-a",Relation::InstanceOf=>"instance-of",Relation::RelatedTo=>"related-to"}}
fn parse(s:&str)->Result<Relation>{match s{"is-a"=>Ok(Relation::IsA),"instance-of"=>Ok(Relation::InstanceOf),"related-to"=>Ok(Relation::RelatedTo),_=>Err(Error::InvalidInput)}}
#[derive(Clone,Copy)]
pub enum MessageKind{LearningNeed,CompetencyProposal}
impl MessageKind{fn key(self)->&'static str{match self{Self::LearningNeed=>"learning_need",Self::CompetencyProposal=>"competency_proposal"}}}
#[derive(Clone,Copy)]
pub struct Grants<'a>{pub scope:&'a str,pub query:bool,pub learning:bool,pub diagnostic:bool}
/// Central owns the logical process and dispatch; Hypothalamus owns its cognitive subsystem.
pub struct Central{
    scope:String, conn:Connection, _writer:Connection, hypothalamus:HypothalamicRuntime,
    life:Ledger, queue:Store, physiology:Journal, planner:Planner,
    engine_evidence:crate::engine_evidence_store::EvidenceJournal,
}
/// Compatibility name for existing laboratory consumers.
pub type Runtime=Central;
impl Central{
    pub fn open(root:&Path,scope:&str,grants:Grants<'_>)->Result<Self>{
        if !valid(scope)||scope!=grants.scope||!grants.query||!root.is_dir(){return Err(Error::NotOwner);}
        let lock=Connection::open(root.join("runtime-writer.sqlite3"))?;
        lock.busy_timeout(Duration::ZERO)?;
        lock.execute_batch("BEGIN IMMEDIATE")?;
        let mut conn=Connection::open(root.join("runtime.sqlite3"))?;
        conn.busy_timeout(Duration::from_secs(5))?;
        let tx=conn.transaction_with_behavior(TransactionBehavior::Immediate)?;
        let app:i32=tx.query_row("PRAGMA application_id",[],|r|r.get(0))?;
        let version:i32=tx.query_row("PRAGMA user_version",[],|r|r.get(0))?;
        let count:i64=tx.query_row("SELECT count(*) FROM sqlite_schema WHERE name NOT LIKE 'sqlite_%'",[],|r|r.get(0))?;
        if app==0&&version==0&&count==0{
            tx.pragma_update(None,"application_id",APP_ID)?;
            tx.pragma_update(None,"user_version",6)?;
            tx.execute_batch(SCHEMA)?;
            tx.execute_batch(BLOOD_SCHEMA)?;
            tx.execute_batch(EXPERIENCE_SCHEMA)?;
            tx.execute_batch(neuron_registry::SCHEMA)?;
            tx.execute("INSERT INTO runtime_meta VALUES(1,?1)",[scope])?;
        }else if app!=APP_ID||!matches!(version,2|3|4|5|6){return Err(Error::ForeignDatabase);}
        let saved:String=tx.query_row("SELECT scope FROM runtime_meta WHERE id=1",[],|r|r.get(0))?;
        if saved!=scope{return Err(Error::NotOwner);}
        if version==2 {
            tx.execute("ALTER TABLE observations ADD COLUMN outcome TEXT NOT NULL DEFAULT 'unrecorded'",[])?;
            tx.pragma_update(None,"user_version",3)?;
        }
        if matches!(version,2|3) {
            tx.execute_batch(neuron_registry::SCHEMA)?;
            tx.pragma_update(None,"user_version",4)?;
        }
        if matches!(version,2|3|4){
            tx.execute_batch(EXPERIENCE_SCHEMA)?;
            tx.pragma_update(None,"user_version",5)?;
        }
        if matches!(version,2|3|4|5){
            tx.execute_batch(BLOOD_SCHEMA)?;
            tx.pragma_update(None,"user_version",6)?;
        }
        tx.execute("UPDATE blood_calls SET state='uncertain' WHERE state='intent'",[])?;
        // An abandoned cross-database effect is never automatically replayed.
        tx.execute("UPDATE lessons SET state='uncertain' WHERE state IN ('intent','assessment_intent')",[])?;
        tx.execute("UPDATE neural_messages SET state='uncertain' WHERE state='delivering'",[])?;
        tx.commit()?;
        conn.pragma_update(None,"journal_mode","WAL")?;
        conn.pragma_update(None,"synchronous","FULL")?;
        let hypothalamus=HypothalamicRuntime::open(&root.join("ontology.sqlite3"),scope)?;
        let life=Ledger::open(&root.join("life.sqlite3"))?;
        let queue=Store::open(&root.join("queue.sqlite3"))?;
        let physiology=Journal::open(&root.join("physiology.sqlite3"))?;
        let engine_evidence=crate::engine_evidence_store::EvidenceJournal::open(&root.join("engine-evidence.sqlite3"),scope)?;
        Ok(Self{scope:scope.into(),conn,_writer:lock,hypothalamus,life,queue,physiology,planner:Planner::default(),engine_evidence})
    }
    fn check(&self,g:Grants<'_>,learning:bool)->Result<()>{
        if g.scope!=self.scope||!g.query||(learning&&!g.learning){Err(Error::NotOwner)}else{Ok(())}
    }
    fn governance(&self,g:Grants<'_>,admin:GovernanceGrant<'_>)->Result<()>{
        self.check(g,true)?;
        if admin.scope!=self.scope||!admin.authorized{return Err(Error::NotOwner);}
        Ok(())
    }
    /// Candidate descriptor proposed under Central's explicit authority.
    /// Does not install executable code or assign new privileges.
    pub fn register_neuron(&mut self,g:Grants<'_>,admin:GovernanceGrant<'_>,id:&str,mission:&str,source:&str)->Result<()>{
        self.governance(g,admin)?;
        neuron_registry::require(&self.conn,"creator","creator",Effect::ProposeLearning)?;
        neuron_registry::register(&mut self.conn,id,mission,source)
    }
    pub fn set_neuron_enabled(&mut self,g:Grants<'_>,admin:GovernanceGrant<'_>,id:&str,value:bool,reference:&str)->Result<()>{
        self.governance(g,admin)?;
        neuron_registry::enabled(&mut self.conn,id,value,reference)
    }
    pub fn neuron(&self,g:Grants<'_>,id:&str)->Result<Option<Neuron>>{
        self.check(g,false)?;
        neuron_registry::get(&self.conn,id)
    }
    pub fn neuron_audit_count(&self,g:Grants<'_>,id:&str)->Result<i64>{
        self.check(g,false)?;
        neuron_registry::audit_count(&self.conn,id)
    }
    /// Central invokes the only dynamic candidate duty: inspect an authorized
    /// cognitive frame. Return measured counts, not an arbitrary action.
    pub fn run_observer(&mut self,g:Grants<'_>,id:&str,reference:&str)->Result<(usize,usize)>{
        self.check(g,true)?;
        neuron_registry::require(&self.conn,id,"observer",Effect::Observe)?;
        let frame=self.cognitive_frame(g,None)?;
        let result=(frame.crystal.lived.len(),frame.needs.len());
        neuron_registry::record_observation(&mut self.conn,id,reference)?;
        Ok(result)
    }
    pub fn seed_from_trusted_adapter(&mut self,g:Grants<'_>,key:&str,t:&Triple,source:&str,review:&str,time:i64)->Result<String>{
        self.check(g,true)?;
        self.hypothalamus.seed_from_trusted_adapter(key,t,Polarity::Supports,source,review,time)
    }
    /// Explicit, one-shot Blood adapter. No confirmation or promotion.
    /// The caller must verify the model and supply fresh telemetry.
    /// Read-only eligibility check. A fresh throwaway planner prevents the
    /// missing-telemetry probe from changing live metabolic state.
    pub fn hybrid_eligible(&self,g:Grants<'_>,input:&str)->Result<bool>{
        use triade_core::{adaptive::{Planner,Residency},hybrid::{Admission,ResultKind},model_router::Inventory};
        self.check(g,false)?;
        let admission=Admission{now_ms:0,sample:None,inventory:Inventory::default(),residency:Residency::Empty,authorized:true,cpu_verified:false};
        let result=self.hypothalamus.hybrid_answer(input,&mut Planner::default(),&admission,|_,_,_|Err(()))?;
        Ok(result.model_calls==0&&matches!(result.kind,ResultKind::ResourceBlocked(_)))
    }
    pub fn hybrid_query<F>(&mut self,g:Grants<'_>,reference:&str,input:&str,admission:&triade_core::hybrid::Admission,generate:F)->Result<ResultRecord>
    where F:FnOnce(&str,&str,u32)->std::result::Result<String,()>{
        self.check(g,false)?;
        if !valid(reference)||input.len()>2048||!admission.authorized{return Err(Error::InvalidInput);}
        let n:i64=self.conn.query_row("SELECT count(*) FROM blood_calls",[],|r|r.get(0))?;
        let duplicate:i64=self.conn.query_row("SELECT count(*) FROM blood_calls WHERE ref=?1",[reference],|r|r.get(0))?;
        if n>=128||duplicate!=0{return Err(Error::Conflict);}
        let conn=&self.conn;
        let mut began=false;
        let result=self.hypothalamus.hybrid_answer(input,&mut self.planner,admission,|system,prompt,limit|{
            conn.execute("INSERT INTO blood_calls VALUES(?1,'intent',NULL)",[reference]).map_err(|_|())?;
            began=true;
            generate(system,prompt,limit)
        })?;
        if result.model_calls!=u8::from(began){return Err(Error::Conflict);}
        if began{
            let outcome=match result.kind{ResultKind::NeedsConfirmation{..}=>"proposal",ResultKind::Deferred=>"abstained",ResultKind::ModelFailed=>"rejected",_=>"other"};
            if conn.execute("UPDATE blood_calls SET state='finished',outcome=?1 WHERE ref=?2 AND state='intent'",params![outcome,reference])?!=1{return Err(Error::Conflict);}
        }
        Ok(result)
    }
    pub fn query(&mut self,g:Grants<'_>,reference:&str,input:&str)->Result<ResultRecord>{
        self.check(g,false)?;
        if !valid(reference){return Err(Error::InvalidInput);}
        let duplicate:i64=self.conn.query_row("SELECT (SELECT count(*) FROM observations WHERE ref=?1)+(SELECT count(*) FROM deferred_conversations WHERE ref=?1)",[reference],|r|r.get(0))?;
        let count:i64=self.conn.query_row("SELECT (SELECT count(*) FROM observations)+(SELECT count(*) FROM deferred_conversations)",[],|r|r.get(0))?;
        if duplicate!=0||count>=256{return Err(Error::Conflict);}
        let r=self.hypothalamus.query(input)?;
        if let ResultKind::Symbolic{query,answer}=&r.kind{
            let outcome=match answer{Answer::Supported(_)=>"supported",Answer::Refuted(_)=>"refuted",Answer::Unknown=>"unknown",Answer::Conflict=>"conflict",Answer::BudgetExceeded=>"budget"};
            self.conn.execute("INSERT INTO observations VALUES(?1,?2,?3,?4,?5)",
                params![reference,query.subject,rel(query.relation),query.object,outcome])?;
        }else{
            self.conn.execute("INSERT INTO deferred_conversations VALUES(?1)",[reference])?;
        }
        Ok(r)
    }
    /// Bodega adapter contract: scoped, explicit recall authorization.
    /// A pointer only, never proof or a copied memory body.
    pub fn recall_reference(&mut self,g:Grants<'_>,consent:bool,reference:&str,topic:&str)->Result<()>{
        self.check(g,false)?;
        if !consent{return Err(Error::NotOwner);}
        if !valid(reference)||!valid(topic){return Err(Error::InvalidInput);}
        let n:i64=self.conn.query_row("SELECT count(*) FROM recalled_memory",[],|r|r.get(0))?;
        if n>=256{return Err(Error::Conflict);}
        self.conn.execute("INSERT INTO recalled_memory VALUES(?1,?2)",params![reference,topic])?;
        Ok(())
    }
    pub fn withdraw_recall(&mut self,g:Grants<'_>,reference:&str)->Result<bool>{
        self.check(g,false)?;
        Ok(self.conn.execute("DELETE FROM recalled_memory WHERE ref=?1",[reference])?==1)
    }
    fn experience_entries(&self)->Result<Vec<Episode>>{
        let mut episodes=Vec::new();
        let mut stmt=self.conn.prepare("SELECT ref FROM deferred_conversations ORDER BY ref")?;
        for row in stmt.query_map([],|r|r.get::<_,String>(0))?{
            let reference=row?;
            episodes.push(Episode{key:format!("conversation:{reference}"),reference,kind:EpisodeKind::ConversationDeferred,outcome:EpisodeOutcome::Deferred,topics:vec![],mission:None});
        }
        let mut stmt=self.conn.prepare("SELECT seq,neuron,action,reference FROM neuron_audit ORDER BY seq")?;
        let mut rows=stmt.query([])?;
        while let Some(r)=rows.next()?{
            let seq:i64=r.get(0)?;let neuron:String=r.get(1)?;let action:String=r.get(2)?;
            let outcome=match action.as_str(){"register"=>EpisodeOutcome::Registered,"suspend"=>EpisodeOutcome::Suspended,"resume"=>EpisodeOutcome::Resumed,"observe"=>EpisodeOutcome::Observed,_=>return Err(Error::Conflict)};
            episodes.push(Episode{key:format!("neuron:{seq}"),reference:r.get(3)?,kind:EpisodeKind::NeuronOperation,outcome,topics:vec![neuron],mission:None});
        }
        let mut stmt=self.conn.prepare("SELECT run,kind,subject,object,state,reference FROM neural_messages WHERE state IN ('delivered','uncertain') ORDER BY run,kind")?;
        let mut rows=stmt.query([])?;
        while let Some(r)=rows.next()?{
            let run:String=r.get(0)?;let kind:String=r.get(1)?;let state:String=r.get(4)?;
            episodes.push(Episode{key:format!("delivery:{run}:{kind}"),reference:r.get(5)?,kind:EpisodeKind::Delivery,
                outcome:if state=="delivered"{EpisodeOutcome::Delivered}else{EpisodeOutcome::Uncertain},topics:vec![r.get(2)?,r.get(3)?],mission:Some(run)});
        }
        for (id,kind,state) in self.physiology.experience_entries()?{
            let outcome=match state.as_str(){"verified"=>EpisodeOutcome::Verified,"blocked"=>EpisodeOutcome::Blocked,"uncertain"|"intent"=>EpisodeOutcome::Uncertain,_=>return Err(Error::Conflict)};
            episodes.push(Episode{key:format!("diagnostic:{id}"),reference:format!("physiology:{id}"),kind:EpisodeKind::Diagnostic,outcome,topics:vec![kind],mission:None});
        }
        let mut stmt=self.conn.prepare("SELECT ref,state,outcome FROM blood_calls ORDER BY ref")?;
        let mut rows=stmt.query([])?;
        while let Some(r)=rows.next()?{
            let reference:String=r.get(0)?;let state:String=r.get(1)?;let outcome:Option<String>=r.get(2)?;
            let outcome=match (state.as_str(),outcome.as_deref()){
                ("intent"|"uncertain",None)=>EpisodeOutcome::Uncertain,
                ("finished",Some("proposal"))=>EpisodeOutcome::ProposedInterpretation,
                ("finished",Some("abstained"))=>EpisodeOutcome::Abstained,
                ("finished",Some("rejected"))=>EpisodeOutcome::RejectedOutput,
                ("finished",Some("other"))=>EpisodeOutcome::Unrecorded,
                _=>return Err(Error::Conflict),
            };
            episodes.push(Episode{key:format!("blood:{reference}"),reference,kind:EpisodeKind::Blood,outcome,topics:vec!["qwen".into()],mission:None});
        }
        episodes.extend(self.engine_evidence.episodes()?);
        let mut stmt=self.conn.prepare("SELECT ref,topic FROM recalled_memory ORDER BY ref")?;
        let mut rows=stmt.query([])?;
        while let Some(r)=rows.next()?{
            let reference:String=r.get(0)?;
            episodes.push(Episode{key:format!("memory:{reference}"),reference,kind:EpisodeKind::MemoryReference,outcome:EpisodeOutcome::RecalledOnly,topics:vec![r.get(1)?],mission:None});
        }
        Ok(episodes)
    }
    pub fn cognitive_frame(&self,g:Grants<'_>,focus:Option<&Triple>)->Result<CognitiveFrame>{
        self.check(g,false)?;
        let mut stmt=self.conn.prepare("SELECT ref,subject,relation,object,outcome FROM observations ORDER BY rowid")?;
        let mut rows=stmt.query([])?;let mut lived=Vec::new();
        while let Some(r)=rows.next()?{
            let relation:String=r.get(2)?;
            let outcome:String=r.get(4)?;
            let outcome=match outcome.as_str(){
                "supported"=>ExperiencedOutcome::Supported,"refuted"=>ExperiencedOutcome::Refuted,
                "unknown"=>ExperiencedOutcome::Unknown,"conflict"=>ExperiencedOutcome::Conflict,
                "budget"=>ExperiencedOutcome::BudgetExceeded,"unrecorded"=>ExperiencedOutcome::Unrecorded,
                _=>return Err(Error::Conflict),
            };
            lived.push(LivedQuery{reference:r.get(0)?,query:Triple{subject:r.get(1)?,relation:parse(&relation)?,object:r.get(3)?},outcome});
        }
        self.hypothalamus.integrate(lived,self.experience_entries()?,focus)
    }
    /// Explicitly authorized evidence withdrawal; review state is recomputed
    /// from the graph on next frame. No automatic reversal or re-promotion.
    pub fn revoke_review(&mut self,g:Grants<'_>,admin:GovernanceGrant<'_>,run:&str,key:&str,reason:&str,time:i64)->Result<String>{
        self.governance(g,admin)?;
        self.hypothalamus.revoke_review(run,key,reason,time)
    }
    pub fn missions(&self,g:Grants<'_>)->Result<Vec<Mission>>{
        let frame=self.cognitive_frame(g,None)?;
        let mut missions=frame.needs;
        let adaptation=frame.adaptation;
        // Suppress targets with a pending or uncertain cross-store effect.
        let mut filtered=Vec::new();
        for m in missions.drain(..){
            if let Target::Query(t)=&m.target{
                // Central does not dispatch ordinary research for a target
                // requiring review of changed knowledge.
                if m.action==Action::Research&&adaptation.requires_review(t){continue;}
                let n:i64=self.conn.query_row("SELECT count(*) FROM lessons WHERE subject=?1 AND relation=?2 AND object=?3 AND state IN ('intent','proposed','assessment_intent','uncertain')",
                    params![t.subject,rel(t.relation),t.object],|r|r.get(0))?;
                if n!=0{continue;}
            }
            filtered.push(m);
        }
        Ok(filtered)
    }
    /// Internal Qualia -> Creator mailbox. Stage only an actual current gap.
    /// No packet or caller text can grant learning permission.
    pub fn stage_need(&mut self,g:Grants<'_>,run:&str,t:&Triple)->Result<()>{
        self.check(g,true)?;
        if !valid(run)||!valid(&t.subject)||!valid(&t.object){return Err(Error::InvalidInput);}
        let m=self.missions(g)?.into_iter().find(|m|m.action==Action::Research&&m.target==Target::Query(t.clone())).ok_or(Error::Conflict)?;
        let reference=m.evidence_refs.first().ok_or(Error::Conflict)?;
        let n:i64=self.conn.query_row("SELECT count(*) FROM neural_messages",[],|r|r.get(0))?;
        if n>=256{return Err(Error::Conflict);}
        self.conn.execute("INSERT INTO neural_messages VALUES(?1,'learning_need',?2,?3,?4,?5,'pending')",
            params![run,t.subject,rel(t.relation),t.object,reference])?;
        Ok(())
    }
    /// Bounded autonomous proposal dispatch over the existing durable
    /// educational mailbox. Never executes assessment or model inference.
    /// Caller owns the session authorization and consumes one budget unit
    /// per effect, even on error. No general Runner task is manufactured.
    pub fn educational_step(&mut self,g:Grants<'_>,now:u64,sample:Option<triade_core::adaptive::Sample>)->Result<u8>{
        use triade_core::{adaptive::Power,governor::{admit,Resources,Work,Decision}};
        self.check(g,true)?;
        let Some(s)=sample else{return Ok(0);};
        if s.sampled_at_ms>now||now-s.sampled_at_ms>5000||s.low_memory||s.battery_percent>100||s.power!=Power::External
            ||admit(Some(Resources{available_mib:s.available_mib,thermal:s.thermal}),Work::Formation,true)!=Decision::Allowed{return Ok(0);}
        neuron_registry::require(&self.conn,"creator","creator",Effect::ProposeLearning)?;
        let eligible=self.missions(g)?;
        let pending:Option<(String,String,String,String)>=self.conn.query_row(
            "SELECT run,subject,relation,object FROM neural_messages WHERE kind='learning_need' AND state='pending' AND run LIKE 'auto:%' ORDER BY rowid LIMIT 1",[],
            |r|Ok((r.get(0)?,r.get(1)?,r.get(2)?,r.get(3)?))).optional()?;
        if let Some((run,subject,relation,object))=pending{
            let t=Triple{subject,relation:parse(&relation)?,object};
            if !eligible.iter().any(|m|m.action==Action::Research&&m.target==Target::Query(t.clone())){return Ok(0);}
            let time=i64::try_from(now).map_err(|_|Error::Overflow)?.max(self.hypothalamus.last_event_time()?.checked_add(1).ok_or(Error::Overflow)?).max(1);
            self.propose_target(g,&run,&t,"auto:unverified",time)?;
            return Ok(2);
        }
        for m in eligible{
            let Target::Query(t)=m.target else{continue;};
            if m.action!=Action::Research||!valid(&t.subject)||!valid(&t.object){continue;}
            // Never repeat a previously attempted target automatically,
            // even if the past lesson was rejected or its evidence revoked.
            let n:i64=self.conn.query_row("SELECT (SELECT count(*) FROM lessons WHERE subject=?1 AND relation=?2 AND object=?3)+(SELECT count(*) FROM neural_messages WHERE subject=?1 AND relation=?2 AND object=?3)",params![t.subject,rel(t.relation),t.object],|r|r.get(0))?;
            if n!=0{continue;}
            let seq:i64=self.conn.query_row("SELECT count(*) FROM neural_messages",[],|r|r.get(0))?;
            let run=format!("auto:{}",seq+1);
            self.stage_need(g,&run,&t)?;
            return Ok(1);
        }
        Ok(0)
    }
    /// Read-only, versioned fixed-width projection. No raw memories, prompts
    /// or cross-scope information. A missing frame is an error, not zeros.
    pub fn dashboard_counts(&self,g:Grants<'_>)->Result<[i64;16]>{
        self.check(g,false)?;
        let f=self.cognitive_frame(g,None)?;
        let count=|sql:&str|->Result<i64>{Ok(self.conn.query_row(sql,[],|r|r.get(0))?)};
        let (staged,proposed)=self.educational_counts(g)?;
        let runner=f.history.episodes.iter().filter(|e|e.kind==EpisodeKind::Diagnostic&&e.outcome==EpisodeOutcome::Verified).count();
        let blood=f.history.episodes.iter().filter(|e|e.kind==EpisodeKind::Blood).count();
        Ok([1,count("SELECT count(*) FROM neurons")?,count("SELECT count(*) FROM neurons WHERE enabled=1")?,
            f.history.lived_count as i64,f.history.recalled_count as i64,f.experiential_ontology.edges.len() as i64,
            f.needs.len() as i64,f.adaptation.advice.len() as i64,staged,proposed,
            count("SELECT count(*) FROM lessons WHERE state='reviewed'")?,f.history.uncertain_count as i64,
            runner as i64,blood as i64,f.adaptation.unsupported_targets as i64,
            (f.adaptation.pv14.get("humildad").ok_or(Error::Conflict)?*100.0).round() as i64])
    }
    pub fn educational_counts(&self,g:Grants<'_>)->Result<(i64,i64)>{
        self.check(g,false)?;
        let staged=self.conn.query_row("SELECT count(*) FROM neural_messages WHERE run LIKE 'auto:%' AND kind='learning_need' AND state='pending'",[],|r|r.get(0))?;
        let proposed=self.conn.query_row("SELECT count(*) FROM lessons WHERE run LIKE 'auto:%' AND state='proposed'",[],|r|r.get(0))?;
        Ok((staged,proposed))
    }
    pub fn message_state(&self,g:Grants<'_>,run:&str,kind:MessageKind)->Result<Option<String>>{
        self.check(g,false)?;
        Ok(self.conn.query_row("SELECT state FROM neural_messages WHERE run=?1 AND kind=?2",params![run,kind.key()],|r|r.get(0)).optional()?)
    }
    /// Explicitly authorized, bounded symbolic lesson proposal; not a scheduler.
    /// Source is a trusted adapter reference, not proof. No model call.
    /// Explicit user-supplied taxonomy proposal, NOT a trusted assessment.
    /// Allows a clean installation to acquire vocabulary without asserting truth.
    /// Versioned, externally sourced curriculum, distinct from user hypotheses.
    /// Fixed trusted adapter; cannot be supplied or rewritten by Blood.
    /// Source map: docs/TRIADE_RUST_M09_FORMATIVE_CURRICULUM.md.
    pub fn teach_geometry_v1(&mut self,g:Grants<'_>)->Result<String>{self.teach_curriculum(g,"geometry-v1")}
    pub fn teach_curriculum(&mut self,g:Grants<'_>,id:&str)->Result<String>{
        self.check(g,true)?;
        neuron_registry::require(&self.conn,"creator","creator",Effect::ProposeLearning)?;
        neuron_registry::require(&self.conn,"trainer","trainer",Effect::WriteExperimentalMemory)?;
        let curriculum=crate::curriculum_catalog::get(id).ok_or(Error::InvalidInput)?;
        let run=curriculum.run;let source=curriculum.source;
        let [a,b,c,control]=curriculum.concepts;
        let duplicate:i64=self.conn.query_row("SELECT count(*) FROM lessons WHERE run=?1",[run],|row|row.get(0))?;
        let count:i64=self.conn.query_row("SELECT count(*) FROM lessons",[],|row|row.get(0))?;
        let messages:i64=self.conn.query_row("SELECT count(*) FROM neural_messages",[],|row|row.get(0))?;
        if duplicate!=0||count>=128||messages>254{return Err(Error::Conflict);}
        let time=self.hypothalamus.last_event_time()?.checked_add(1).ok_or(Error::Overflow)?.max(1);
        let assessed_at=time.checked_add(1).ok_or(Error::Overflow)?;
        let t=|a:&str,b:&str|Triple{subject:a.into(),relation:Relation::IsA,object:b.into()};
        let tx=self.conn.transaction_with_behavior(TransactionBehavior::Immediate)?;
        tx.execute("INSERT INTO neural_messages VALUES(?1,'learning_need',?2,'is-a',?3,?4,'delivering')",params![run,a,b,source])?;
        tx.execute("INSERT INTO lessons(run,subject,relation,object,state) VALUES(?1,?2,'is-a',?3,'intent')",params![run,a,b])?;
        tx.commit()?;
        let raw=format!("C\t{a}\t{a}\nC\t{b}\t{b}\nC\t{c}\t{c}\nC\t{control}\t{control}\nH\t{a}\tis-a\t{b}\tsupports\nH\t{b}\tis-a\t{c}\tsupports");
        let receipt=self.hypothalamus.propose(run,source,time,&raw)?;
        if !receipt.starts_with("proposed=2:concepts=")||!receipt.ends_with(":duplicates=0"){return Err(Error::Conflict);}
        let handoff=self.hypothalamus.pending_handoff(run)?.ok_or(Error::Conflict)?;
        use triade_core::packet::{Binding,Organ};
        use triade_core::trainer::Expected;
        handoff.validate(&Binding{scope:&self.scope,run_id:run,producer:Organ::Creator,receiver:Organ::Trainer,now_ms:time as u64}).map_err(|_|Error::InvalidInput)?;
        let tx=self.conn.transaction_with_behavior(TransactionBehavior::Immediate)?;
        if tx.execute("UPDATE lessons SET state='proposed',receipt=?1 WHERE run=?2 AND state='intent'",params![receipt,run])?!=1{return Err(Error::Conflict);}
        if tx.execute("UPDATE neural_messages SET state='delivered' WHERE run=?1 AND kind='learning_need' AND state='delivering'",[run])?!=1{return Err(Error::Conflict);}
        tx.execute("INSERT INTO neural_messages VALUES(?1,'competency_proposal',?2,'is-a',?3,?4,'pending')",params![run,a,b,handoff.packet_id])?;
        tx.commit()?;
        // Evidence from a different publisher than the proposal. The
        // transfer relation is NOT included among the taught edges.
        let evidence=[
            IndependentEvidence{claim_id:format!("{run}:hyp:4"),triple:t(a,b),polarity:Polarity::Supports,reference:curriculum.evidence[0].into()},
            IndependentEvidence{claim_id:format!("{run}:hyp:5"),triple:t(b,c),polarity:Polarity::Supports,reference:curriculum.evidence[1].into()}
        ];
        let cases=[
            Case{id:"direct1".into(),query:t(a,b),expected:Expected::Supported},
            Case{id:"direct2".into(),query:t(b,c),expected:Expected::Supported},
            Case{id:"transfer".into(),query:t(a,c),expected:Expected::Supported},
            Case{id:"control".into(),query:t(control,a),expected:Expected::Unknown}
        ];
        self.assess_from_trusted_adapter(g,run,assessed_at,&evidence,&cases)
    }
    /// Withdraw one reviewed catalog edge; the historical lesson receipt remains historical.
    pub fn withdraw_curriculum_edge(&mut self,g:Grants<'_>,admin:GovernanceGrant<'_>,id:&str)->Result<()>{
        self.governance(g,admin)?;
        let curriculum=crate::curriculum_catalog::get(id).ok_or(Error::InvalidInput)?;
        if self.lesson_state(g,curriculum.run)?.as_deref()!=Some("reviewed"){return Err(Error::Conflict);}
        let time=self.hypothalamus.last_event_time()?.checked_add(1).ok_or(Error::Overflow)?;
        self.revoke_review(g,admin,&format!("{}:withdraw",curriculum.run),&format!("{}:hyp:4",curriculum.run),"owner:withdrawal",time)?;
        Ok(())
    }
    pub fn onboard_hypothesis(&mut self,g:Grants<'_>,run:&str,subject:&str,object:&str,source:&str)->Result<()>{
        self.check(g,true)?;
        neuron_registry::require(&self.conn,"creator","creator",Effect::ProposeLearning)?;
        let key=|x:&str|!x.is_empty()&&x.len()<=48&&x.bytes().all(|b|b.is_ascii_lowercase()||b.is_ascii_digit());
        if !valid(run)||!run.starts_with("user:")||!key(subject)||!key(object)||subject==object||!valid(source)||!source.starts_with("user-source:")||source.len()<=12{return Err(Error::InvalidInput);}
        let count:i64=self.conn.query_row("SELECT count(*) FROM lessons",[],|row|row.get(0))?;
        let messages:i64=self.conn.query_row("SELECT count(*) FROM neural_messages",[],|row|row.get(0))?;
        let duplicate:i64=self.conn.query_row("SELECT count(*) FROM lessons WHERE subject=?1 AND relation='is-a' AND object=?2",params![subject,object],|row|row.get(0))?;
        if count>=128||messages>254||duplicate!=0{return Err(Error::Conflict);}
        let time=self.hypothalamus.last_event_time()?.checked_add(1).ok_or(Error::Overflow)?.max(1);
        let tx=self.conn.transaction_with_behavior(TransactionBehavior::Immediate)?;
        tx.execute("INSERT INTO neural_messages VALUES(?1,'learning_need',?2,'is-a',?3,?4,'delivering')",params![run,subject,object,source])?;
        tx.execute("INSERT INTO lessons(run,subject,relation,object,state) VALUES(?1,?2,'is-a',?3,'intent')",params![run,subject,object])?;
        tx.commit()?;
        let raw=format!("C\t{subject}\t{subject}\nC\t{object}\t{object}\nH\t{subject}\tis-a\t{object}\tsupports");
        let receipt=self.hypothalamus.propose(run,source,time,&raw)?;
        if !receipt.starts_with("proposed=1:concepts=")||!receipt.ends_with(":duplicates=0"){return Err(Error::Conflict);}
        let handoff=self.hypothalamus.pending_handoff(run)?.ok_or(Error::Conflict)?;
        use triade_core::packet::{Binding,Organ};
        handoff.validate(&Binding{scope:&self.scope,run_id:run,producer:Organ::Creator,receiver:Organ::Trainer,now_ms:time as u64}).map_err(|_|Error::InvalidInput)?;
        let tx=self.conn.transaction_with_behavior(TransactionBehavior::Immediate)?;
        if tx.execute("UPDATE lessons SET state='proposed',receipt=?1 WHERE run=?2 AND state='intent'",params![receipt,run])?!=1{return Err(Error::Conflict);}
        if tx.execute("UPDATE neural_messages SET state='delivered' WHERE run=?1 AND kind='learning_need' AND state='delivering'",[run])?!=1{return Err(Error::Conflict);}
        tx.execute("INSERT INTO neural_messages VALUES(?1,'competency_proposal',?2,'is-a',?3,?4,'pending')",params![run,subject,object,handoff.packet_id])?;
        tx.commit()?;
        Ok(())
    }
    pub fn propose_target(&mut self,g:Grants<'_>,run:&str,t:&Triple,source:&str,time:i64)->Result<String>{
        self.propose_target_inner(g,run,t,source,time,||{})
    }
    fn propose_target_inner<F:FnOnce()>(&mut self,g:Grants<'_>,run:&str,t:&Triple,source:&str,time:i64,after_commit:F)->Result<String>{
        self.check(g,true)?;
        neuron_registry::require(&self.conn,"creator","creator",Effect::ProposeLearning)?;
        if !valid(run)||!valid(&t.subject)||!valid(&t.object)||!valid(source){return Err(Error::InvalidInput);}
        if !self.missions(g)?.iter().any(|m|m.action==Action::Research&&m.target==Target::Query(t.clone())){
            return Err(Error::Conflict);
        }
        let n:i64=self.conn.query_row("SELECT count(*) FROM lessons",[],|r|r.get(0))?;
        if n>=128{return Err(Error::Conflict);}
        let tx=self.conn.transaction_with_behavior(TransactionBehavior::Immediate)?;
        if tx.execute("UPDATE neural_messages SET state='delivering' WHERE run=?1 AND kind='learning_need' AND subject=?2 AND relation=?3 AND object=?4 AND state='pending'",
            params![run,t.subject,rel(t.relation),t.object])?!=1{return Err(Error::Conflict);}
        tx.execute("INSERT INTO lessons(run,subject,relation,object,state) VALUES(?1,?2,?3,?4,'intent')",
            params![run,t.subject,rel(t.relation),t.object])?;
        tx.commit()?;
        let raw=format!("H\t{}\t{}\t{}\tsupports",t.subject,rel(t.relation),t.object);
        let receipt=self.hypothalamus.propose(run,source,time,&raw)?;
        after_commit();
        if receipt!="proposed=1:concepts=0:duplicates=0"{return Err(Error::Conflict);}
        let handoff=self.hypothalamus.pending_handoff(run)?.ok_or(Error::Conflict)?;
        use triade_core::packet::{Binding,Organ};
        handoff.validate(&Binding{scope:&self.scope,run_id:run,producer:Organ::Creator,receiver:Organ::Trainer,now_ms:time as u64}).map_err(|_|Error::InvalidInput)?;
        let tx=self.conn.transaction_with_behavior(TransactionBehavior::Immediate)?;
        if tx.execute("UPDATE lessons SET state='proposed',receipt=?1 WHERE run=?2 AND state='intent'",params![receipt,run])?!=1{return Err(Error::Conflict);}
        if tx.execute("UPDATE neural_messages SET state='delivered' WHERE run=?1 AND kind='learning_need' AND state='delivering'",[run])?!=1{return Err(Error::Conflict);}
        tx.execute("INSERT INTO neural_messages VALUES(?1,'competency_proposal',?2,?3,?4,?5,'pending')",
            params![run,t.subject,rel(t.relation),t.object,handoff.packet_id])?;
        tx.commit()?;
        Ok(receipt)
    }
    pub fn assess_from_trusted_adapter(&mut self,g:Grants<'_>,run:&str,time:i64,evidence:&[IndependentEvidence],cases:&[Case])->Result<String>{
        self.check(g,true)?;
        neuron_registry::require(&self.conn,"trainer","trainer",Effect::WriteExperimentalMemory)?;
        let handoff=self.hypothalamus.pending_handoff(run)?.ok_or(Error::Conflict)?;
        use triade_core::packet::{Binding,Organ};
        if time<=0{return Err(Error::InvalidInput);}
        handoff.validate(&Binding{scope:&self.scope,run_id:run,producer:Organ::Creator,receiver:Organ::Trainer,now_ms:time as u64}).map_err(|_|Error::InvalidInput)?;
        let tx=self.conn.transaction_with_behavior(TransactionBehavior::Immediate)?;
        if tx.execute("UPDATE neural_messages SET state='delivering' WHERE run=?1 AND kind='competency_proposal' AND reference=?2 AND state='pending'",params![run,handoff.packet_id])?!=1{return Err(Error::Conflict);}
        if tx.execute("UPDATE lessons SET state='assessment_intent',receipt=NULL WHERE run=?1 AND state='proposed'",[run])?!=1{return Err(Error::Conflict);}
        tx.commit()?;
        let receipt=self.hypothalamus.assess_from_trusted_adapter(run,time,evidence,cases)?;
        let state=if receipt.starts_with("ImprovedExperimental:"){"reviewed"}else{"rejected"};
        let tx=self.conn.transaction_with_behavior(TransactionBehavior::Immediate)?;
        if tx.execute("UPDATE lessons SET state=?1,receipt=?2 WHERE run=?3 AND state='assessment_intent'",params![state,receipt,run])?!=1{return Err(Error::Conflict);}
        if tx.execute("UPDATE neural_messages SET state='delivered' WHERE run=?1 AND kind='competency_proposal' AND state='delivering'",[run])?!=1{return Err(Error::Conflict);}
        tx.commit()?;
        Ok(receipt)
    }
    pub fn lesson_state(&self,g:Grants<'_>,run:&str)->Result<Option<String>>{
        self.check(g,false)?;
        Ok(self.conn.query_row("SELECT state FROM lessons WHERE run=?1",[run],|r|r.get(0)).optional()?)
    }
    /// Service observer and inference use the same process-resident planner.
    /// No demand means no model may be loaded by the observer.
    pub fn software_opportunities(&self,g:Grants<'_>,observed:u32)->Result<u32>{
        self.check(g,false)?;
        triade_core::adaptive_qualia::software_opportunities(observed).ok_or(Error::InvalidInput)
    }
    /// Only opening a compiled tool in the foreground, after explicit local
    /// consent. No permission grant or claim that the tool completed work.
    pub fn admit_tool_launch(&self,g:Grants<'_>,observed:u32,index:u32,consent:bool)->Result<bool>{
        self.check(g,false)?;
        if index>=8{return Err(Error::InvalidInput);}
        Ok(consent&&(self.software_opportunities(g,observed)?&(1<<index))!=0)
    }
    /// Trusted diagnostic adapter only. Grants are not authentication.
    /// No JNI/UI ingestion, automatic execution or ontology truth promotion.
    pub fn record_engine_evidence(&mut self,g:Grants<'_>,reference:&str,batch:triade_core::engine_evidence::Batch)->Result<()>{
        self.check(g,false)?;
        if !g.diagnostic{return Err(Error::NotOwner);}
        self.engine_evidence.append(reference,batch)
    }
    /// Laboratory-only typed observations. Never accept an external JSON batch
    /// as physical evidence; this entrypoint cannot create physical advice.
    pub fn record_lab_observations(&mut self,g:Grants<'_>,reference:&str,
        collector:triade_core::engine_observation::LabCollector,observed_at_ms:u64)->Result<()>{
        self.check(g,false)?;
        if !g.diagnostic{return Err(Error::NotOwner);}
        if !reference.starts_with("lab-observation:"){return Err(Error::InvalidInput);}
        let batch=collector.finish(observed_at_ms).map_err(|_|Error::InvalidInput)?;
        if batch.key.context.environment!=triade_core::engine_evidence::Environment::SoftwareLab{
            return Err(Error::InvalidInput);
        }
        self.engine_evidence.append(reference,batch)
    }
    pub fn attach_motor_telemetry(&mut self,g:Grants<'_>,reference:&str,payload:&str)->Result<usize>{
        self.check(g,false)?;
        if !g.diagnostic{return Err(Error::NotOwner);}
        if !reference.starts_with("lab-observation:"){return Err(Error::InvalidInput);}
        self.engine_evidence.attach_telemetry(reference,payload)
    }
    pub fn compare_motor_metabolism(&self,g:Grants<'_>,cpu:&str,gpu:&str)->Result<crate::engine_evidence_store::MetabolicAssessment>{
        self.check(g,false)?;
        if !g.diagnostic||!g.learning{return Err(Error::NotOwner);}
        self.engine_evidence.compare_metabolic(cpu,gpu)
    }
    pub fn motor_telemetry_count(&self,g:Grants<'_>,reference:&str)->Result<usize>{
        self.check(g,false)?;
        if !g.diagnostic{return Err(Error::NotOwner);}
        self.engine_evidence.telemetry_count(reference)
    }
    /// Read-only reconciliation of a frozen laboratory draft.
    pub fn reconcile_lab_observations(&self,g:Grants<'_>,reference:&str,
        collector:triade_core::engine_observation::LabCollector)->Result<i32>{
        self.check(g,false)?;
        if !g.diagnostic{return Err(Error::NotOwner);}
        if !reference.starts_with("lab-observation:"){return Err(Error::InvalidInput);}
        let batch=collector.finish(1).map_err(|_|Error::InvalidInput)?;
        self.engine_evidence.reconcile_summary(reference,batch)
    }
    /// Creator/Trainer lab evaluation of four existing journal receipts.
    /// Read-only: no dispatch, persistence of hypothesis, or route promotion.
    pub fn assess_engine_learning(&self,g:Grants<'_>,discovery_cpu:&str,discovery_gpu:&str,
        confirmation_cpu:&str,confirmation_gpu:&str)->Result<Option<triade_core::engine_learning::Assessment>>{
        self.check(g,false)?;
        if !g.diagnostic||!g.learning{return Err(Error::NotOwner);}
        use triade_core::engine_learning::{propose,assess};
        let cpu=self.engine_evidence.receipt(discovery_cpu)?;
        let gpu=self.engine_evidence.receipt(discovery_gpu)?;
        let Some(h)=propose(discovery_cpu,&cpu,discovery_gpu,&gpu).map_err(|_|Error::InvalidInput)? else{return Ok(None);};
        let cpu2=self.engine_evidence.receipt(confirmation_cpu)?;
        let gpu2=self.engine_evidence.receipt(confirmation_gpu)?;
        Ok(Some(assess(&h,confirmation_cpu,&cpu2,confirmation_gpu,&gpu2).map_err(|_|Error::InvalidInput)?))
    }
    /// Experimental durable Creator proposal; no execution or route authority.
    pub fn persist_motor_hypothesis(&mut self,g:Grants<'_>,id:&str,cpu:&str,gpu:&str)->Result<()>{
        self.check(g,false)?;
        if !g.diagnostic||!g.learning{return Err(Error::NotOwner);}
        self.engine_evidence.persist_hypothesis(id,cpu,gpu)
    }
    /// Formative assessment of a stored proposal from distinct later receipts.
    pub fn persist_motor_assessment(&mut self,g:Grants<'_>,id:&str,cpu:&str,gpu:&str)->Result<triade_core::engine_learning::Assessment>{
        self.check(g,false)?;
        if !g.diagnostic||!g.learning{return Err(Error::NotOwner);}
        self.engine_evidence.persist_assessment(id,cpu,gpu)
    }
    /// Explicit bounded Central tick for one pending motor hypothesis.
    /// No execution, model load, or physical route permission.
    pub fn motor_learning_step(&mut self,g:Grants<'_>)->Result<String>{
        self.check(g,false)?;
        if !g.diagnostic||!g.learning{return Err(Error::NotOwner);}
        self.engine_evidence.motor_learning_step()
    }
    pub fn motor_assessment(&self,g:Grants<'_>,id:&str)->Result<Option<triade_core::engine_learning::Assessment>>{
        self.check(g,false)?;
        if !g.diagnostic||!g.learning{return Err(Error::NotOwner);}
        self.engine_evidence.learning_assessment(id)
    }
    pub fn engine_evidence_count(&self,g:Grants<'_>)->Result<i64>{
        self.check(g,false)?;
        if !g.diagnostic{return Err(Error::NotOwner);}
        self.engine_evidence.count()
    }
    pub fn engine_advice(&self,g:Grants<'_>,context:&triade_core::engine_evidence::Context,
        keys:&[triade_core::engine_evidence::Key],now:u64,sample:triade_core::adaptive::Sample,busy:bool)
        ->Result<std::result::Result<triade_core::engine_evidence::Advice,triade_core::engine_evidence::Reject>>{
        self.check(g,false)?;
        if !g.diagnostic{return Err(Error::NotOwner);}
        Ok(self.engine_evidence.snapshot()?.recommend(context,keys,now,sample,true,busy))
    }
    /// Diagnostic permission only: not authorization for model inference.
    pub fn admit_gpu_probe(&self,g:Grants<'_>,sample:triade_core::adaptive::Sample)->Result<bool>{
        use triade_core::adaptive::Power;
        self.check(g,false)?;
        Ok(!sample.low_memory&&sample.available_mib>=1024&&sample.thermal<=1
            &&sample.battery_percent<=100&&(sample.power==Power::External||sample.battery_percent>=30))
    }
    pub fn hardware_advice(&self,g:Grants<'_>,observation:triade_core::adaptive_qualia::HardwareObservation)->Result<u32>{
        self.check(g,false)?;
        Ok(triade_core::adaptive_qualia::hardware_advice(observation))
    }
    pub fn monitor_resources(&mut self,g:Grants<'_>,now:u64,sample:Option<triade_core::adaptive::Sample>,residency:triade_core::adaptive::Residency)->Result<triade_core::adaptive::Plan>{
        self.check(g,false)?;
        Ok(self.planner.plan(now,sample,residency,None,triade_core::model_router::Inventory::default(),true,false))
    }
    /// Startup reconciliation is separate from execution. Never dispatch here.
    pub fn reconcile_diagnostics(&mut self,g:Grants<'_>)->Result<usize>{
        self.check(g,false)?;
        if !g.diagnostic{return Err(Error::NotOwner);}
        self.physiology.recover(&mut self.life,&mut self.queue)
    }
    pub fn diagnostic(&mut self,g:Grants<'_>)->Result<i64>{
        self.check(g,false)?;
        if !g.diagnostic{return Err(Error::NotOwner);}
        self.physiology.recover(&mut self.life,&mut self.queue)?;
        self.physiology.record_model_block(&mut Planner::default())?;
        self.physiology.diagnostic(&mut self.life,&mut self.queue,false)
    }
    pub fn integrity(&self,g:Grants<'_>)->Result<bool>{
        self.check(g,false)?;
        let own:String=self.conn.query_row("PRAGMA integrity_check",[],|r|r.get(0))?;
        Ok(own=="ok"&&self.hypothalamus.integrity()?=="ok"&&self.life.integrity()?=="ok"&&self.queue.integrity()?=="ok"&&self.physiology.integrity()?=="ok"&&self.engine_evidence.integrity()?)
    }
}

#[cfg(test)]
mod certification_tests{
    use super::*;
    fn t(a:&str,b:&str)->Triple{Triple{subject:a.into(),relation:Relation::IsA,object:b.into()}}
    fn g()->Grants<'static>{Grants{scope:"lab",query:true,learning:true,diagnostic:true}}
    struct Temp(std::path::PathBuf);
    impl Temp{
        fn new()->Self{
            let n=std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).unwrap().as_nanos();
            let p=std::env::temp_dir().join(format!("triade-cert-{}-{n}",std::process::id()));
            std::fs::create_dir(&p).unwrap();Self(p)
        }
    }
    impl Drop for Temp{fn drop(&mut self){let _=std::fs::remove_dir_all(&self.0);}}

    #[test]
    fn engine_learning_reads_scoped_journal_without_promotion(){
        use triade_core::diagnostic_receipt::{Backend,DiagnosticBatch};
        use triade_core::engine_learning::Verdict;
        let root=Temp::new();
        let mut central=Central::open(&root.0,"lab",g()).unwrap();
        let answers:[&[u8];4]=[b"blue",b"4",b"a","cálido".as_bytes()];
        for (reference,backend,time,ms) in [
            ("lab-observation:c1",Backend::Cpu,1,1000),
            ("lab-observation:g1",Backend::VulkanSafe12,2,700),
            ("lab-observation:c2",Backend::Cpu,3,1000),
            ("lab-observation:g2",Backend::VulkanSafe12,4,800)]{
            let mut batch=DiagnosticBatch::new(backend,"fixture".into());
            for case in 0..4{for rep in 0..3{
                let mut metrics=vec![0,12,1,ms,512000,0];
                if backend==Backend::VulkanSafe12{metrics[5]=12;metrics.extend([12,25,1048576]);}
                batch.completed(case,rep,&metrics,answers[case as usize],1).unwrap();
            }}
            central.record_lab_observations(g(),reference,batch.into_collector(),time).unwrap();
        }
        drop(central);
        let central=Central::open(&root.0,"lab",g()).unwrap();
        let assess=|grant|central.assess_engine_learning(grant,"lab-observation:c1","lab-observation:g1","lab-observation:c2","lab-observation:g2");
        assert_eq!(assess(g()).unwrap().unwrap().verdict,Verdict::SupportedExperimental);
        assert!(assess(Grants{learning:false,..g()}).is_err());
        assert_eq!(central.engine_evidence_count(g()).unwrap(),4);
        assert!(central.integrity(g()).unwrap());
        println!("H64_ENGINE_LEARNING_PASS discovery=true confirmation=true restart=true synthetic=true production=false");
    }

    #[test]
    fn motor_learning_persists_proposal_and_assessment(){
        use triade_core::diagnostic_receipt::{Backend,DiagnosticBatch};
        use triade_core::engine_learning::Verdict;
        let root=Temp::new();
        let mut central=Central::open(&root.0,"lab",g()).unwrap();
        let answers:[&[u8];4]=[b"blue",b"4",b"a","cálido".as_bytes()];
        for (reference,backend,time,ms) in [
            ("lab-observation:c1",Backend::Cpu,1,1000),
            ("lab-observation:g1",Backend::VulkanSafe12,2,700),
            ("lab-observation:c2",Backend::Cpu,3,1000),
            ("lab-observation:g2",Backend::VulkanSafe12,4,800)]{
            let mut batch=DiagnosticBatch::new(backend,"fixture".into());
            for case in 0..4{for rep in 0..3{
                let mut metrics=vec![0,12,1,ms,512000,0];
                if backend==Backend::VulkanSafe12{metrics[5]=12;metrics.extend([12,25,1048576]);}
                batch.completed(case,rep,&metrics,answers[case as usize],1).unwrap();
            }}
            central.record_lab_observations(g(),reference,batch.into_collector(),time).unwrap();
        }
        assert!(central.persist_motor_hypothesis(Grants{learning:false,..g()},"h1","lab-observation:c1","lab-observation:g1").is_err());
        central.persist_motor_hypothesis(g(),"h1","lab-observation:c1","lab-observation:g1").unwrap();
        assert!(central.persist_motor_hypothesis(g(),"h2","lab-observation:c1","lab-observation:g1").is_err());
        assert!(central.motor_assessment(g(),"h1").unwrap().is_none());
        drop(central);
        let mut central=Central::open(&root.0,"lab",g()).unwrap();
        assert!(central.persist_motor_assessment(g(),"h1","lab-observation:c1","lab-observation:g1").is_err());
        let report=central.persist_motor_assessment(g(),"h1","lab-observation:c2","lab-observation:g2").unwrap();
        assert_eq!(report.verdict,Verdict::SupportedExperimental);
        assert!(central.persist_motor_assessment(g(),"h1","lab-observation:c2","lab-observation:g2").is_err());
        drop(central);
        let central=Central::open(&root.0,"lab",g()).unwrap();
        assert_eq!(central.motor_assessment(g(),"h1").unwrap().unwrap(),report);
        let assess=|grant|central.assess_engine_learning(grant,"lab-observation:c1","lab-observation:g1","lab-observation:c2","lab-observation:g2");
        assert_eq!(assess(g()).unwrap().unwrap().verdict,Verdict::SupportedExperimental);
        assert!(assess(Grants{learning:false,..g()}).is_err());
        assert_eq!(central.engine_evidence_count(g()).unwrap(),4);
        assert!(central.integrity(g()).unwrap());
        println!("H64_MOTOR_MEMORY_PASS proposal=true assessment=true restart=true synthetic=true production=false");
    }

    #[test]
    fn metabolic_comparison_requires_complete_matching_observations(){
        use triade_core::diagnostic_receipt::{Backend,DiagnosticBatch};
        let root=Temp::new();let mut c=Central::open(&root.0,"lab",g()).unwrap();
        let answers:[&[u8];4]=[b"blue",b"4",b"a","caliente".as_bytes()];
        let cr="lab-observation:mc";let gr="lab-observation:mg";
        for (r,backend,time,ms) in [(cr,Backend::Cpu,1,1000),(gr,Backend::VulkanSafe12,2,700)]{
            let mut batch=DiagnosticBatch::new(backend,"fixture".into());
            for case in 0..4{for rep in 0..3{
                let mut metrics=vec![0,12,1,ms,512000,0];
                if backend==Backend::VulkanSafe12{metrics[5]=12;metrics.extend([12,25,1048576]);}
                batch.completed(case,rep,&metrics,answers[case as usize],1).unwrap();
            }}
            c.record_lab_observations(g(),r,batch.into_collector(),time).unwrap();
        }
        assert!(c.compare_motor_metabolism(g(),cr,gr).is_err());
        for (r,energy,temp) in [(cr,100,320),(gr,80,350)]{
            let mut payload="metabolic-v1".to_string();
            for i in 0..12{payload.push_str(&format!("\n{i}:2,1000,1000,2048,0,1,1,300,{temp},{temp},80,80,0,0,{energy},10,1"));}
            c.attach_motor_telemetry(g(),r,&payload).unwrap();
        }
        let a=c.compare_motor_metabolism(g(),cr,gr).unwrap();
        assert!(a.conditions_match&&a.latency_supported&&a.thermal_regression&&!a.available_ram_regression);
        assert_eq!(a.device_energy_delta_nwh,Some((1200,960)));
        assert!(c.compare_motor_metabolism(Grants{learning:false,..g()},cr,gr).is_err());
        assert_eq!(c.engine_evidence_count(g()).unwrap(),2);
        println!("H64_METABOLIC_ASSESSMENT_PASS read_only=true thermal_regression=true complete_only=true physical=false");
    }

    #[test]
    fn metabolic_memory_attaches_only_to_existing_trial(){
        use triade_core::diagnostic_wire::decode;
        let root=Temp::new();let mut c=Central::open(&root.0,"lab",g()).unwrap();
        let r="lab-observation:metabolic";
        let payload="metabolic-v1\n0:2,1000,1000,2048,0,1,1,300,320,320,80,80,0,0,-1,10,1";
        assert!(c.attach_motor_telemetry(g(),r,payload).is_err());
        c.record_lab_observations(g(),r,decode("h64-v1\tcpu\tfixture\nC\t1\t0,12,1,100,512000,0\t626c7565").unwrap(),9).unwrap();
        assert!(c.attach_motor_telemetry(Grants{diagnostic:false,..g()},r,payload).is_err());
        assert_eq!(c.attach_motor_telemetry(g(),r,payload).unwrap(),1);
        assert_eq!(c.attach_motor_telemetry(g(),r,payload).unwrap(),1);
        assert!(c.attach_motor_telemetry(g(),r,&payload.replace("2048","2049")).is_err());
        assert!(c.attach_motor_telemetry(g(),r,&payload.replace("\n0:","\n1:")).is_err());
        drop(c);
        let c=Central::open(&root.0,"lab",g()).unwrap();
        assert_eq!(c.motor_telemetry_count(g(),r).unwrap(),1);
        assert_eq!(c.engine_evidence_count(g()).unwrap(),1);
        assert!(c.integrity(g()).unwrap());
        println!("H64_METABOLIC_MEMORY_PASS restart=true exact_attachment=true idempotent=true physical=false");
    }

    #[test]
    fn motor_reconciliation_checks_saved_summary_without_writes(){
        use triade_core::diagnostic_wire::decode;
        let root=Temp::new();
        let mut c=Central::open(&root.0,"lab",g()).unwrap();
        let reference="lab-observation:reconcile";
        let wire="h64-v1\tcpu\tfixture\nC\t1\t0,12,1,100,512000,0\t626c7565";
        let different="h64-v1\tcpu\tfixture\nC\t1\t0,12,1,101,512000,0\t626c7565";
        assert_eq!(c.reconcile_lab_observations(g(),reference,decode(wire).unwrap()).unwrap(),0);
        c.record_lab_observations(g(),reference,decode(wire).unwrap(),9).unwrap();
        drop(c);
        let c=Central::open(&root.0,"lab",g()).unwrap();
        assert_eq!(c.reconcile_lab_observations(g(),reference,decode(wire).unwrap()).unwrap(),1);
        assert_eq!(c.reconcile_lab_observations(g(),reference,decode(different).unwrap()).unwrap(),2);
        assert!(c.reconcile_lab_observations(Grants{diagnostic:false,..g()},reference,decode(wire).unwrap()).is_err());
        assert_eq!(c.engine_evidence_count(g()).unwrap(),1);
        assert!(c.integrity(g()).unwrap());
        println!("H64_RECONCILIATION_PASS absent=true match=true conflict=true restart=true no_write=true");
    }

    #[test]
    fn motor_learning_handoff_recovers_pending(){
        use triade_core::diagnostic_receipt::{Backend,DiagnosticBatch};
        use triade_core::engine_learning::Verdict;
        let root=Temp::new();
        let mut central=Central::open(&root.0,"lab",g()).unwrap();
        let answers:[&[u8];4]=[b"blue",b"4",b"a","cálido".as_bytes()];
        for (reference,backend,time,ms) in [
            ("lab-observation:c1",Backend::Cpu,1,1000),
            ("lab-observation:g1",Backend::VulkanSafe12,2,700)]{
            let mut batch=DiagnosticBatch::new(backend,"fixture".into());
            for case in 0..4{for rep in 0..3{
                let mut metrics=vec![0,12,1,ms,512000,0];
                if backend==Backend::VulkanSafe12{metrics[5]=12;metrics.extend([12,25,1048576]);}
                batch.completed(case,rep,&metrics,answers[case as usize],1).unwrap();
            }}
            central.record_lab_observations(g(),reference,batch.into_collector(),time).unwrap();
        }
        central.persist_motor_hypothesis(g(),"h1","lab-observation:c1","lab-observation:g1").unwrap();
        assert_eq!(central.motor_learning_step(g()).unwrap(),"waiting:h1");
        drop(central);
        let mut central=Central::open(&root.0,"lab",g()).unwrap();
        assert!(central.motor_learning_step(Grants{diagnostic:false,..g()}).is_err());
        for (reference,backend,time,ms) in [
            ("lab-observation:c2",Backend::Cpu,3,1000),
            ("lab-observation:g2",Backend::VulkanSafe12,4,800)]{
            let mut batch=DiagnosticBatch::new(backend,"fixture".into());
            for case in 0..4{for rep in 0..3{
                let mut metrics=vec![0,12,1,ms,512000,0];
                if backend==Backend::VulkanSafe12{metrics[5]=12;metrics.extend([12,25,1048576]);}
                batch.completed(case,rep,&metrics,answers[case as usize],1).unwrap();
            }}
            central.record_lab_observations(g(),reference,batch.into_collector(),time).unwrap();
        }
        assert_eq!(central.motor_learning_step(g()).unwrap(),"evaluated:h1:supported-experimental");
        assert_eq!(central.motor_learning_step(g()).unwrap(),"idle");
        drop(central);
        let mut central=Central::open(&root.0,"lab",g()).unwrap();
        assert_eq!(central.motor_assessment(g(),"h1").unwrap().unwrap().verdict,Verdict::SupportedExperimental);
        assert_eq!(central.motor_learning_step(g()).unwrap(),"idle");
        assert_eq!(central.engine_evidence_count(g()).unwrap(),4);
        assert!(central.integrity(g()).unwrap());
        println!("H64_MOTOR_HANDOFF_PASS pending=true restart=true exactly_once_commit=true synthetic=true production=false");
    }

    #[test]
    fn diagnostic_receipt_projects_to_cognition(){
        use triade_core::diagnostic_receipt::{Backend,DiagnosticBatch};
        use triade_core::adaptive_qualia::{Action as AdviceAction,Target as AdviceTarget};
        let root=Temp::new();
        let mut central=Central::open(&root.0,"lab",g()).unwrap();
        let mut batch=DiagnosticBatch::new(Backend::VulkanSafe12,"fixture".into());
        batch.completed(0,0,&[0,12,1,700,512000,12,12,25,1048576],b"blue",1).unwrap();
        batch.worker_lost(0,1,true).unwrap();
        central.record_lab_observations(g(),"lab-observation:jni-fixture",batch.into_collector(),10).unwrap();
        drop(central);
        let central=Central::open(&root.0,"lab",g()).unwrap();
        let frame=central.cognitive_frame(g(),None).unwrap();
        assert!(frame.history.episodes.iter().any(|e|e.reference=="lab-observation:jni-fixture"&&e.outcome==EpisodeOutcome::Uncertain));
        assert!(frame.adaptation.advice.iter().any(|a|a.action==AdviceAction::ReviewEngineEvidence&&a.target==AdviceTarget::EngineReceipt("lab-observation:jni-fixture".into())));
        assert!(central.integrity(g()).unwrap());
        println!("H64_JNI_RECEIPT_PROJECTION_PASS restart=true crystal=true qualia=true synthetic=true physical=false production=false");
    }

    #[test]
    fn lab_observations_project_without_physical_authority(){
        use triade_core::engine_evidence::{Context,Engine,Environment,Key,Reject};
        use triade_core::engine_observation::{LabCollector,Observation,Exit};
        use triade_core::adaptive::{Sample,Power};
        use triade_core::experience_ontology::{Association,Topic};
        use triade_core::adaptive_qualia::{Action as AdviceAction,Target as AdviceTarget};
        let root=Temp::new();
        let context=Context{environment:Environment::PhysicalDevice,device:"lab-fixture".into(),
            engine_revision:"a".repeat(40),model_sha256:"b".repeat(64),suite_revision:"four-v2".into(),
            workload:"generation".into(),context_tokens:1024};
        let make=|failed:bool|{
            let mut collector=LabCollector::new(context.clone(),Engine::VulkanSystem,"fixture".into(),"safe".into());
            let answers:[&[u8];4]=[b"blue",b"4",b"a","cálido".as_bytes()];
            for case in 0..4 {
                for rep in 0..3 {
                    collector.observe(Observation{case,repetition:rep,
                        exit:if failed{Exit::Timeout}else{Exit::Completed},
                        output:answers[case as usize],elapsed_ms:100,peak_rss_kib:512000,
                        offloaded_layers:4,accelerator_buffer_bytes:1024}).unwrap();
                    if failed{return collector;}
                }
            }
            collector
        };
        let mut r=Central::open(&root.0,"lab",g()).unwrap();
        assert!(r.record_lab_observations(Grants{diagnostic:false,..g()},"lab-observation:denied",make(false),10).is_err());
        assert!(r.record_lab_observations(g(),"external:claim",make(false),10).is_err());
        r.record_lab_observations(g(),"lab-observation:ok",make(false),10).unwrap();
        r.record_lab_observations(g(),"lab-observation:timeout",make(true),20).unwrap();
        assert!(r.record_lab_observations(g(),"lab-observation:old",make(false),15).is_err());
        assert_eq!(r.engine_evidence_count(g()).unwrap(),2);
        drop(r);
        let r=Central::open(&root.0,"lab",g()).unwrap();
        assert!(r.integrity(g()).unwrap());
        let frame=r.cognitive_frame(g(),None).unwrap();
        assert!(frame.history.episodes.iter().any(|e|e.reference=="lab-observation:ok"
            && e.outcome==EpisodeOutcome::Observed));
        assert!(frame.history.episodes.iter().any(|e|e.reference=="lab-observation:timeout"
            && e.outcome==EpisodeOutcome::Uncertain));
        assert!(frame.experiential_ontology.edges.iter().any(|e|e.evidence_ref=="lab-observation:timeout"
            && e.association==Association::ObservedTopic(Topic::EngineEvidence("vulkan-system".into()))));
        assert!(frame.adaptation.advice.iter().any(|a|a.action==AdviceAction::ReviewEngineEvidence
            && a.target==AdviceTarget::EngineReceipt("lab-observation:timeout".into())));
        let key=Key{context:context.clone(),engine:Engine::VulkanSystem,driver:"fixture".into(),profile:"safe".into()};
        let sample=Sample{sampled_at_ms:30,available_mib:4096,thermal:0,battery_percent:90,power:Power::External,low_memory:false};
        assert_eq!(r.engine_advice(g(),&context,&[key],30,sample,false).unwrap(),Err(Reject::NoBaseline));
        println!("H64_LAB_PROJECTION_PASS restart=true crystal=true ontology=true qualia=true physical=false production=false");
    }

    #[test]
    fn engine_evidence_survives_restart_and_failure(){
        use triade_core::engine_evidence::*;
        use triade_core::adaptive::{Sample,Power};
        let root=Temp::new();
        let context=Context{environment:Environment::PhysicalDevice,device:"synthetic-fixture".into(),
            engine_revision:"a".repeat(40),model_sha256:"b".repeat(64),suite_revision:"four-v2".into(),
            workload:"generation".into(),context_tokens:1024};
        let key=|engine|Key{context:context.clone(),engine,driver:"fixture-v1".into(),profile:"safe".into()};
        let cpu=key(Engine::Cpu);let gpu=key(Engine::VulkanSystem);
        let keys=[cpu.clone(),gpu.clone()];
        let batch=|key:Key,ms,time|{let offload=key.engine!=Engine::Cpu;Batch{key,stage:Stage::Inference,observed_at_ms:time,
            trials:(0..12).map(|i|Trial{case:i/3,repetition:i%3,outcome:Outcome::Correct,
                elapsed_ms:ms,peak_rss_mib:700,offload_observed:offload}).collect()}};
        let sample=Sample{sampled_at_ms:100,available_mib:4096,thermal:0,battery_percent:90,power:Power::External,low_memory:false};
        let advice=|r:&Central|r.engine_advice(g(),&context,&keys,100,sample,false).unwrap().unwrap().key.engine;
        let mut r=Central::open(&root.0,"lab",g()).unwrap();
        assert!(r.record_engine_evidence(Grants{diagnostic:false,..g()},"denied",batch(cpu.clone(),1000,10)).is_err());
        r.record_engine_evidence(g(),"cpu:1",batch(cpu.clone(),1000,10)).unwrap();
        r.record_engine_evidence(g(),"gpu:1",batch(gpu.clone(),700,20)).unwrap();
        assert_eq!(advice(&r),Engine::VulkanSystem);
        drop(r);
        let mut r=Central::open(&root.0,"lab",g()).unwrap();
        assert_eq!(advice(&r),Engine::VulkanSystem);
        let mut fail=batch(gpu.clone(),700,30);fail.trials[0].outcome=Outcome::Timeout;
        r.record_engine_evidence(g(),"gpu:failure",fail).unwrap();
        assert_eq!(advice(&r),Engine::Cpu);
        assert!(r.record_engine_evidence(g(),"gpu:old",batch(gpu.clone(),500,25)).is_err());
        assert!(r.record_engine_evidence(g(),"cpu:1",batch(cpu.clone(),800,40)).is_err());
        assert_eq!(r.engine_evidence_count(g()).unwrap(),3);
        assert!(r.integrity(g()).unwrap());
        drop(r);
        let r=Central::open(&root.0,"lab",g()).unwrap();
        assert_eq!(advice(&r),Engine::Cpu);
        assert_eq!(r.engine_evidence_count(g()).unwrap(),3);
        assert!(r.integrity(g()).unwrap());
        let frame=r.cognitive_frame(g(),None).unwrap();
        let episodes:Vec<_>=frame.history.episodes.iter().filter(|e|e.kind==EpisodeKind::EngineEvidence).collect();
        assert_eq!(episodes.len(),3);
        assert!(episodes.iter().any(|e|e.reference=="gpu:1"&&e.outcome==EpisodeOutcome::Verified));
        assert!(episodes.iter().any(|e|e.reference=="gpu:failure"&&e.outcome==EpisodeOutcome::Uncertain));
        use triade_core::experience_ontology::{Association,Topic};
        assert!(frame.experiential_ontology.edges.iter().any(|e|e.evidence_ref=="gpu:failure"&&
            e.association==Association::ObservedTopic(Topic::EngineEvidence("vulkan-system".into()))));
        use triade_core::adaptive_qualia::{Action as AdviceAction,Target as AdviceTarget};
        assert!(frame.adaptation.advice.iter().any(|a|a.action==AdviceAction::ReviewEngineEvidence&&
            a.target==AdviceTarget::EngineReceipt("gpu:failure".into())));
        assert!(frame.needs.is_empty());
        assert_eq!(advice(&r),Engine::Cpu);
        println!("ENGINE_EXPERIENCE_PASS history=true typed_association=true review=true restart=true synthetic=true production=false");
        println!("ENGINE_EVIDENCE_DURABLE_PASS restart=true failure_retained=true synthetic=true production=false");
    }

    #[test]
    fn software_tool_admission_is_scoped_and_explicit(){
        let root=Temp::new();let r=Central::open(&root.0,"lab",g()).unwrap();
        assert_eq!(r.software_opportunities(g(),5).unwrap(),5);
        assert!(r.software_opportunities(g(),256).is_err());
        assert!(!r.admit_tool_launch(g(),5,0,false).unwrap());
        assert!(!r.admit_tool_launch(g(),5,1,true).unwrap());
        assert!(r.admit_tool_launch(g(),5,2,true).unwrap());
        assert!(r.admit_tool_launch(g(),255,8,true).is_err());
        assert!(r.admit_tool_launch(Grants{scope:"other",query:true,learning:false,diagnostic:false},255,0,true).is_err());
    }
    #[test]
    fn curriculum_android_sequence_with_reopen_and_prior_queries(){
        let root=Temp::new();
        let scope="android-cognitive-lab";
        let grant=Grants{scope,query:true,learning:true,diagnostic:false};
        let mut central=Central::open(&root.0,scope,grant).expect("first Central");
        let geometry=central.teach_curriculum(grant,"geometry-v1").expect("geometry assessment");
        assert!(geometry.starts_with("ImprovedExperimental:1/4/4:transfer=1/2:reviewed=2:regressions=0:model_calls=0"),"{geometry}");
        for (reference,input) in [
            ("curriculum:direct","¿cuadrado es un tipo de rectangulo?"),
            ("curriculum:transfer","¿cuadrado es un tipo de cuadrilatero?")]{
            assert!(matches!(central.query(grant,reference,input).expect(reference).kind,ResultKind::Symbolic{answer:Answer::Supported(_),..}),"{reference}");
        }
        assert!(matches!(central.query(grant,"curriculum:control","¿triangulo es un tipo de cuadrado?").unwrap().kind,ResultKind::Symbolic{answer:Answer::Unknown,..}));
        assert!(central.integrity(grant).unwrap());
        drop(central);
        let mut central=Central::open(&root.0,scope,grant).expect("reopen after geometry");
        assert_eq!(central.lesson_state(grant,"catalog:geometry-v1").unwrap().as_deref(),Some("reviewed"));
        assert!(matches!(central.query(grant,"curriculum:retained","¿cuadrado es una clase de cuadrilatero?").unwrap().kind,ResultKind::Symbolic{answer:Answer::Supported(_),..}));
        let numbers=central.teach_curriculum(grant,"numbers-v1").expect("numbers after restart");
        assert!(numbers.starts_with("ImprovedExperimental:1/4/4:transfer=1/2:reviewed=2:regressions=0:model_calls=0"),"{numbers}");
        assert!(matches!(central.query(grant,"numbers:transfer","¿entero es un tipo de real?").unwrap().kind,ResultKind::Symbolic{answer:Answer::Supported(_),..}));
        central.withdraw_curriculum_edge(grant,GovernanceGrant{scope,authorized:true},"numbers-v1").expect("withdrawal");
        assert!(matches!(central.query(grant,"numbers:withdrawn","¿entero es un tipo de real?").unwrap().kind,ResultKind::Symbolic{answer:Answer::Unknown,..}));
        assert!(matches!(central.query(grant,"numbers:remaining","¿racional es un tipo de real?").unwrap().kind,ResultKind::Symbolic{answer:Answer::Supported(_),..}));
        drop(central);
        let mut central=Central::open(&root.0,scope,grant).expect("reopen after withdrawal");
        assert!(matches!(central.query(grant,"numbers:final","¿entero es un tipo de real?").unwrap().kind,ResultKind::Symbolic{answer:Answer::Unknown,..}));
        assert!(central.integrity(grant).unwrap());
        println!("CURRICULUM_RESTART_HOST_PASS scope=android-cognitive-lab models=0 android=false production=false");
    }
    #[test]
    fn catalog_reuses_evaluator_and_withdrawal_changes_current_proof(){
        let root=Temp::new();let mut r=Central::open(&root.0,"lab",g()).unwrap();
        assert!(r.teach_curriculum(g(),"unknown-v1").is_err());
        for id in ["geometry-v1","numbers-v1"]{
            assert!(r.teach_curriculum(g(),id).unwrap().starts_with("ImprovedExperimental:1/4/4:transfer=1/2:reviewed=2:regressions=0:model_calls=0"));
        }
        assert!(matches!(r.query(g(),"n1","¿entero es un tipo de real?").unwrap().kind,ResultKind::Symbolic{answer:Answer::Supported(_),..}));
        let denied=GovernanceGrant{scope:"lab",authorized:false};
        assert!(r.withdraw_curriculum_edge(g(),denied,"numbers-v1").is_err());
        r.withdraw_curriculum_edge(g(),GovernanceGrant{scope:"lab",authorized:true},"numbers-v1").unwrap();
        assert!(matches!(r.query(g(),"n2","¿entero es un tipo de real?").unwrap().kind,ResultKind::Symbolic{answer:Answer::Unknown,..}));
        assert!(matches!(r.query(g(),"n3","¿racional es un tipo de real?").unwrap().kind,ResultKind::Symbolic{answer:Answer::Supported(_),..}));
        drop(r);
        let mut r=Central::open(&root.0,"lab",g()).unwrap();
        assert!(matches!(r.query(g(),"n4","¿entero es un tipo de real?").unwrap().kind,ResultKind::Symbolic{answer:Answer::Unknown,..}));
        assert!(r.integrity(g()).unwrap());
    }
    #[test]
    fn sourced_curriculum_improves_from_clean_and_retains_transfer(){
        let root=Temp::new();let mut r=Central::open(&root.0,"lab",g()).unwrap();
        let denied=Grants{scope:"lab",query:true,learning:false,diagnostic:false};
        assert!(r.teach_geometry_v1(denied).is_err());
        let receipt=r.teach_geometry_v1(g()).unwrap();
        assert!(receipt.starts_with("ImprovedExperimental:1/4/4:transfer=1/2:reviewed=2:regressions=0:model_calls=0"),"{receipt}");
        assert!(r.teach_geometry_v1(g()).is_err());
        assert_eq!(r.lesson_state(g(),"catalog:geometry-v1").unwrap().as_deref(),Some("reviewed"));
        assert!(matches!(r.query(g(),"transfer1","¿cuadrado es un tipo de cuadrilatero?").unwrap().kind,ResultKind::Symbolic{answer:Answer::Supported(_),..}));
        drop(r);
        let mut r=Central::open(&root.0,"lab",g()).unwrap();
        assert!(matches!(r.query(g(),"transfer2","¿cuadrado es una clase de cuadrilatero?").unwrap().kind,ResultKind::Symbolic{answer:Answer::Supported(_),..}));
        assert!(r.integrity(g()).unwrap());
    }
    #[test]
    fn clean_onboarding_retains_vocabulary_not_truth(){
        let root=Temp::new();let mut r=Central::open(&root.0,"lab",g()).unwrap();
        let denied=Grants{scope:"lab",query:true,learning:false,diagnostic:false};
        assert!(r.onboard_hypothesis(denied,"user:1","triangulo","poligono","user-source:book1").is_err());
        r.onboard_hypothesis(g(),"user:1","triangulo","poligono","user-source:book1").unwrap();
        assert_eq!(r.lesson_state(g(),"user:1").unwrap().as_deref(),Some("proposed"));
        assert!(matches!(r.query(g(),"q1","¿triangulo es un tipo de poligono?").unwrap().kind,ResultKind::Symbolic{answer:Answer::Unknown,..}));
        assert!(r.onboard_hypothesis(g(),"user:2","triangulo","poligono","user-source:book2").is_err());
        drop(r);
        let mut r=Central::open(&root.0,"lab",g()).unwrap();
        assert_eq!(r.lesson_state(g(),"user:1").unwrap().as_deref(),Some("proposed"));
        assert!(matches!(r.query(g(),"q2","¿triangulo es una clase de poligono?").unwrap().kind,ResultKind::Symbolic{answer:Answer::Unknown,..}));
        assert!(r.integrity(g()).unwrap());
    }
    #[test]
    fn post_commit_unwind_quarantines_real_proposal_without_replay(){
        let root=Temp::new();let mut r=Central::open(&root.0,"lab",g()).unwrap();
        r.seed_from_trusted_adapter(g(),"s1",&t("a","c"),"s1:source","s1:review",1).unwrap();
        r.seed_from_trusted_adapter(g(),"s2",&t("b","c"),"s2:source","s2:review",2).unwrap();
        for id in ["q1","q2"]{r.query(g(),id,"¿a es un tipo de b?").unwrap();}
        r.stage_need(g(),"r1",&t("a","b")).unwrap();
        let caught=std::panic::catch_unwind(std::panic::AssertUnwindSafe(||{
            let _=r.propose_target_inner(g(),"r1",&t("a","b"),"source",3,||panic!("injected after ontology commit"));
        }));
        assert!(caught.is_err());
        assert!(r.hypothalamus.pending_handoff("r1").unwrap().is_some());
        assert_eq!(r.lesson_state(g(),"r1").unwrap().as_deref(),Some("intent"));
        drop(r);
        let mut r=Central::open(&root.0,"lab",g()).unwrap();
        assert_eq!(r.lesson_state(g(),"r1").unwrap().as_deref(),Some("uncertain"));
        assert_eq!(r.message_state(g(),"r1",MessageKind::LearningNeed).unwrap().as_deref(),Some("uncertain"));
        assert!(r.hypothalamus.pending_handoff("r1").unwrap().is_some());
        assert!(r.propose_target(g(),"r1",&t("a","b"),"source",4).is_err());
        assert!(r.stage_need(g(),"r2",&t("a","b")).is_err());
        assert!(matches!(r.query(g(),"q3","¿a es un tipo de b?").unwrap().kind,ResultKind::Symbolic{answer:Answer::Unknown,..}));
        assert!(r.integrity(g()).unwrap());
    }
    #[test]
    fn migration_preserves_observations_and_scope(){
        let root=Temp::new();let mut r=Central::open(&root.0,"lab",g()).unwrap();
        r.seed_from_trusted_adapter(g(),"s",&t("a","b"),"source","review",1).unwrap();
        r.query(g(),"q1","¿a es un tipo de b?").unwrap();
        drop(r);
        // Construct a schema-v4-shaped fixture from the current lab schema.
        let conn=Connection::open(root.0.join("runtime.sqlite3")).unwrap();
        conn.execute_batch("DROP TABLE deferred_conversations; DROP TABLE recalled_memory; DROP TABLE blood_calls; PRAGMA user_version=4;").unwrap();
        drop(conn);
        let other=Grants{scope:"other",..g()};
        assert!(Central::open(&root.0,"other",other).is_err());
        let conn=Connection::open(root.0.join("runtime.sqlite3")).unwrap();
        let version:i64=conn.query_row("PRAGMA user_version",[],|row|row.get(0)).unwrap();
        assert_eq!(version,4);drop(conn);
        let r=Central::open(&root.0,"lab",g()).unwrap();
        assert_eq!(r.cognitive_frame(g(),None).unwrap().crystal.lived.len(),1);
        assert!(r.cognitive_frame(other,None).is_err());
        assert!(r.integrity(g()).unwrap());
    }
}

#[cfg(test)]
mod blood_recovery_tests{
    use super::*;
    use triade_core::{adaptive::{Backend,Power,Residency,Sample},hybrid::Admission,model_router::{Inventory,Model}};
    #[test]
    fn uncertain_blood_is_retained_and_never_replayed(){
        let root=std::env::temp_dir().join(format!("triade-blood-recovery-{}",std::process::id()));
        std::fs::create_dir(&root).unwrap();
        let g=Grants{scope:"lab",query:true,learning:true,diagnostic:false};
        let mut c=Central::open(&root,"lab",g).unwrap();
        let t=Triple{subject:"perro".into(),relation:Relation::IsA,object:"animal".into()};
        c.seed_from_trusted_adapter(g,"seed",&t,"source","review",1).unwrap();
        let admission=Admission{now_ms:1,sample:Some(Sample{sampled_at_ms:1,available_mib:4096,thermal:0,battery_percent:90,power:Power::External,low_memory:false}),inventory:Inventory{qwen_verified:true,generation_backend_ready:true,..Default::default()},residency:Residency::Empty,authorized:true,cpu_verified:true};
        let caught=std::panic::catch_unwind(std::panic::AssertUnwindSafe(||{
            let _=c.hybrid_query(g,"call1","¿Perro es un animal?",&admission,|_,_,_|panic!("interrupt after intent"));
        }));
        assert!(caught.is_err());drop(c);
        let mut c=Central::open(&root,"lab",g).unwrap();
        assert!(c.hybrid_query(g,"call1","¿Perro es un animal?",&admission,|_,_,_|panic!("must not replay")).is_err());
        let frame=c.cognitive_frame(g,None).unwrap();
        assert!(frame.history.episodes.iter().any(|e|e.kind==EpisodeKind::Blood&&e.outcome==EpisodeOutcome::Uncertain));
        assert!(frame.adaptation.advice.iter().any(|a|a.action==triade_core::adaptive_qualia::Action::ReconcileBlood));
        let idle=Admission{residency:Residency::Idle{model:Model::Qwen,backend:Backend::Cpu,idle_since_ms:1},..admission};
        assert_eq!(c.hybrid_query(g,"call2","¿Perro es un animal?",&idle,|_,_,_|Ok("U".into())).unwrap().model_calls,1);
        assert!(c.cognitive_frame(g,None).unwrap().history.episodes.iter().any(|e|e.kind==EpisodeKind::Blood&&e.outcome==EpisodeOutcome::Abstained));
        drop(c);std::fs::remove_dir_all(root).unwrap();
    }
}

#[cfg(test)]
mod educational_dispatch_tests{
    use super::*;
    use triade_core::{adaptive::{Sample,Power},trainer::Expected};
    fn t(a:&str,b:&str)->Triple{Triple{subject:a.into(),relation:Relation::IsA,object:b.into()}}
    #[test]
    fn dispatch_requires_resources_preserves_hypothesis_and_independent_assessment(){
        let root=std::env::temp_dir().join(format!("triade-education-dispatch-{}",std::process::id()));
        std::fs::create_dir(&root).unwrap();
        let g=Grants{scope:"lab",query:true,learning:true,diagnostic:false};
        let mut c=Central::open(&root,"lab",g).unwrap();
        for (id,a,b,time) in [("s1","perro","animal",1),("s2","luna","individuo",2),("s3","mineral","objeto",3)]{
            c.seed_from_trusted_adapter(g,id,&t(a,b),&format!("{id}:source"),&format!("{id}:review"),time).unwrap();
        }
        for id in ["q1","q2"]{c.query(g,id,"¿Luna es un tipo de perro?").unwrap();}
        let sample=Sample{sampled_at_ms:10,available_mib:4096,thermal:0,battery_percent:90,power:Power::External,low_memory:false};
        assert!(c.educational_step(Grants{learning:false,..g},10,Some(sample)).is_err());
        assert_eq!(c.educational_step(g,10,None).unwrap(),0);
        assert_eq!(c.educational_step(g,10,Some(Sample{power:Power::Battery,..sample})).unwrap(),0);
        assert_eq!(c.educational_step(g,6011,Some(sample)).unwrap(),0);
        assert_eq!(c.educational_step(g,10,Some(sample)).unwrap(),1);
        assert_eq!(c.educational_counts(g).unwrap(),(1,0));
        drop(c);
        let mut c=Central::open(&root,"lab",g).unwrap();
        assert_eq!(c.educational_counts(g).unwrap(),(1,0));
        assert_eq!(c.educational_step(g,10,Some(sample)).unwrap(),2);
        assert_eq!(c.educational_counts(g).unwrap(),(0,1));
        assert_eq!(c.educational_step(g,10,Some(sample)).unwrap(),0);
        assert!(matches!(c.query(g,"pre","¿Luna es un tipo de animal?").unwrap().kind,ResultKind::Symbolic{answer:Answer::Unknown,..}));
        let evidence=[IndependentEvidence{claim_id:"auto:1:hyp:0".into(),triple:t("luna","perro"),polarity:Polarity::Supports,reference:"independent".into()}];
        let cases=[Case{id:"direct".into(),query:t("luna","perro"),expected:Expected::Supported},Case{id:"transfer".into(),query:t("luna","animal"),expected:Expected::Supported},Case{id:"control".into(),query:t("luna","mineral"),expected:Expected::Unknown}];
        assert!(c.assess_from_trusted_adapter(g,"auto:1",11,&evidence,&cases).unwrap().starts_with("ImprovedExperimental:"));
        assert!(matches!(c.query(g,"post","¿Luna es un tipo de animal?").unwrap().kind,ResultKind::Symbolic{answer:Answer::Supported(_),..}));
        assert_eq!(c.educational_step(g,12,Some(sample)).unwrap(),0);
        assert!(c.integrity(g).unwrap());drop(c);
        std::fs::remove_dir_all(root).unwrap();
    }
}
