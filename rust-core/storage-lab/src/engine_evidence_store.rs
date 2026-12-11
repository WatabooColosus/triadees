//! Scoped append-only engine evidence journal, separate from ontology.
//! Trusted adapter only; persisted evidence is not hardware attestation.
use crate::{Error,Result};
use rusqlite::{params,Connection,TransactionBehavior};
use std::{path::Path,time::Duration};
use triade_core::engine_evidence::{Batch,Context,Engine,Environment,EvidenceRegistry,Key,Outcome,Stage,Trial};

const APP_ID:i32=0x54524556;
const LIMIT:i64=128;
const SCHEMA:&str="
CREATE TABLE identity(id INTEGER PRIMARY KEY CHECK(id=1), scope TEXT NOT NULL);
CREATE TABLE receipts(
 seq INTEGER PRIMARY KEY CHECK(seq BETWEEN 1 AND 128),
 ref TEXT NOT NULL UNIQUE CHECK(length(ref) BETWEEN 1 AND 128),
 payload TEXT NOT NULL CHECK(length(CAST(payload AS BLOB)) BETWEEN 1 AND 4096)
);
";
fn label(s:&str)->bool{!s.is_empty()&&s.len()<=128&&s.bytes().all(|b|b.is_ascii_alphanumeric()||b"._:-".contains(&b))}
fn num<T:std::str::FromStr>(s:&str)->Result<T>{s.parse().map_err(|_|Error::InvalidInput)}
fn encode(b:&Batch)->String{
    let c=&b.key.context;
    let env=match c.environment{Environment::SoftwareLab=>0,Environment::PhysicalDevice=>1};
    let engine=match b.key.engine{Engine::Cpu=>0,Engine::VulkanSystem=>1,Engine::VulkanTurnip=>2,Engine::OpenCl=>3,Engine::Npu=>4};
    let stage=match b.stage{Stage::Compute=>0,Stage::Inference=>1};
    let mut lines=vec![format!("{env}\t{}\t{}\t{}\t{}\t{}\t{}\t{engine}\t{}\t{}\t{stage}\t{}",
        c.device,c.engine_revision,c.model_sha256,c.suite_revision,c.workload,c.context_tokens,b.key.driver,b.key.profile,b.observed_at_ms)];
    for t in &b.trials{
        let outcome=match t.outcome{Outcome::Correct=>0,Outcome::Incorrect=>1,Outcome::Crash=>2,Outcome::Timeout=>3,Outcome::Unavailable=>4};
        lines.push(format!("{}\t{}\t{outcome}\t{}\t{}\t{}",t.case,t.repetition,t.elapsed_ms,t.peak_rss_mib,u8::from(t.offload_observed)));
    }
    lines.join("\n")
}
fn decode(s:&str)->Result<Batch>{
    if s.len()>4096{return Err(Error::InvalidInput);}
    let mut lines=s.split('\n');
    let header:Vec<_>=lines.next().ok_or(Error::InvalidInput)?.split('\t').collect();
    let [env,device,revision,model,suite,workload,tokens,engine,driver,profile,stage,time]=header.as_slice()else{return Err(Error::InvalidInput);};
    let environment=match *env{"0"=>Environment::SoftwareLab,"1"=>Environment::PhysicalDevice,_=>return Err(Error::InvalidInput)};
    let engine=match *engine{"0"=>Engine::Cpu,"1"=>Engine::VulkanSystem,"2"=>Engine::VulkanTurnip,"3"=>Engine::OpenCl,"4"=>Engine::Npu,_=>return Err(Error::InvalidInput)};
    let stage=match *stage{"0"=>Stage::Compute,"1"=>Stage::Inference,_=>return Err(Error::InvalidInput)};
    let mut trials=Vec::new();
    for line in lines{
        if trials.len()>=12{return Err(Error::InvalidInput);}
        let fields:Vec<_>=line.split('\t').collect();
        let [case,rep,outcome,elapsed,rss,offload]=fields.as_slice()else{return Err(Error::InvalidInput);};
        let outcome=match *outcome{"0"=>Outcome::Correct,"1"=>Outcome::Incorrect,"2"=>Outcome::Crash,"3"=>Outcome::Timeout,"4"=>Outcome::Unavailable,_=>return Err(Error::InvalidInput)};
        let offload_observed=match *offload{"0"=>false,"1"=>true,_=>return Err(Error::InvalidInput)};
        trials.push(Trial{case:num(case)?,repetition:num(rep)?,outcome,elapsed_ms:num(elapsed)?,peak_rss_mib:num(rss)?,offload_observed});
    }
    let b=Batch{key:Key{context:Context{environment,device:device.to_string(),engine_revision:revision.to_string(),
        model_sha256:model.to_string(),suite_revision:suite.to_string(),workload:workload.to_string(),context_tokens:num(tokens)?},
        engine,driver:driver.to_string(),profile:profile.to_string()},stage,observed_at_ms:num(time)?,trials};
    if encode(&b)!=s{return Err(Error::InvalidInput);}
    Ok(b)
}
fn replay(conn:&Connection)->Result<(EvidenceRegistry,i64)>{
    let mut registry=EvidenceRegistry::default();
    let mut stmt=conn.prepare("SELECT seq,ref,payload FROM receipts ORDER BY seq LIMIT 129")?;
    let mut rows=stmt.query([])?;
    let mut seq=0;
    while let Some(row)=rows.next()?{
        seq+=1;
        let reference:String=row.get(1)?;
        let payload:String=row.get(2)?;
        if seq>LIMIT||row.get::<_,i64>(0)?!=seq||!label(&reference){return Err(Error::Conflict);}
        registry.record(decode(&payload)?).map_err(|_|Error::Conflict)?;
    }
    Ok((registry,seq))
}
pub(crate) struct EvidenceJournal{conn:Connection}
impl EvidenceJournal{
    pub(crate) fn open(path:&Path,scope:&str)->Result<Self>{
        if !label(scope){return Err(Error::InvalidInput);}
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
            tx.execute("INSERT INTO identity VALUES(1,?1)",[scope])?;
        }else if app!=APP_ID||version!=1{return Err(Error::ForeignDatabase);}
        let saved:String=tx.query_row("SELECT scope FROM identity WHERE id=1",[],|r|r.get(0))?;
        if saved!=scope{return Err(Error::NotOwner);}
        replay(&tx)?;
        tx.commit()?;
        conn.pragma_update(None,"journal_mode","WAL")?;
        conn.pragma_update(None,"synchronous","FULL")?;
        Ok(Self{conn})
    }
    pub(crate) fn append(&mut self,reference:&str,batch:Batch)->Result<()>{
        if !label(reference){return Err(Error::InvalidInput);}
        let payload=encode(&batch);
        // Validate key and monotonicity using the same policy as recommendation.
        // Refuse malformed canonical payloads before creating any receipt.
        let tx=self.conn.transaction_with_behavior(TransactionBehavior::Immediate)?;
        let (mut registry,seq)=replay(&tx)?;
        if seq>=LIMIT{return Err(Error::Conflict);}
        registry.record(batch).map_err(|_|Error::Conflict)?;
        decode(&payload)?;
        tx.execute("INSERT INTO receipts VALUES(?1,?2,?3)",params![seq+1,reference,payload])?;
        tx.commit()?;
        Ok(())
    }
    /// Historical records retain namespace and source reference. They do
    /// not certify hardware, change Matrix, or feed an execution queue.
    pub(crate) fn episodes(&self)->Result<Vec<triade_core::crystal::Episode>>{
        use triade_core::crystal::{Episode,EpisodeKind,EpisodeOutcome};
        replay(&self.conn)?;
        let mut stmt=self.conn.prepare("SELECT seq,ref,payload FROM receipts ORDER BY seq LIMIT 128")?;
        let mut rows=stmt.query([])?;
        let mut episodes=Vec::new();
        while let Some(row)=rows.next()?{
            let seq:i64=row.get(0)?;
            let reference:String=row.get(1)?;
            let payload:String=row.get(2)?;
            let batch=decode(&payload)?;
            let engine=match batch.key.engine{Engine::Cpu=>"cpu",Engine::VulkanSystem=>"vulkan-system",Engine::VulkanTurnip=>"vulkan-turnip",Engine::OpenCl=>"opencl",Engine::Npu=>"npu"};
            let environment=match batch.key.context.environment{Environment::SoftwareLab=>"software-lab",Environment::PhysicalDevice=>"physical-device"};
            let stage=match batch.stage{Stage::Compute=>"compute",Stage::Inference=>"inference"};
            let outcome=if batch.trials.iter().any(|t|matches!(t.outcome,Outcome::Crash|Outcome::Timeout)){EpisodeOutcome::Uncertain}
                else if batch.trials.iter().any(|t|t.outcome==Outcome::Incorrect){EpisodeOutcome::RejectedOutput}
                else if batch.trials.iter().any(|t|t.outcome==Outcome::Unavailable){EpisodeOutcome::Blocked}
                else if triade_core::engine_evidence::inference_batch_complete(&batch){EpisodeOutcome::Verified}
                else{EpisodeOutcome::Observed};
            episodes.push(Episode{key:format!("engine-evidence:{seq}"),reference,kind:EpisodeKind::EngineEvidence,outcome,
                topics:vec![engine.into(),environment.into(),stage.into(),batch.key.driver,batch.key.profile,batch.key.context.model_sha256],mission:None});
        }
        Ok(episodes)
    }
    pub(crate) fn snapshot(&self)->Result<EvidenceRegistry>{Ok(replay(&self.conn)?.0)}
    pub(crate) fn count(&self)->Result<i64>{Ok(replay(&self.conn)?.1)}
    pub(crate) fn integrity(&self)->Result<bool>{
        let sqlite:String=self.conn.query_row("PRAGMA integrity_check",[],|r|r.get(0))?;
        Ok(sqlite=="ok"&&replay(&self.conn).is_ok())
    }
}

#[cfg(test)]
mod pv51_tests {
    use super::*;
    use triade_core::adaptive::{Power,Sample};
    fn key(engine:Engine,profile:&str)->Key {
        Key{context:Context{environment:Environment::PhysicalDevice,
            device:"pv51-fixture".into(),engine_revision:"a".repeat(40),
            model_sha256:"b".repeat(64),suite_revision:"four-v2".into(),
            workload:"generation".into(),context_tokens:128},
            engine,driver:"fixture-driver".into(),profile:profile.into()}
    }
    fn batch(key:Key,time:u64,elapsed:u64)->Batch {
        let offload=key.engine!=Engine::Cpu;
        Batch{key,stage:Stage::Inference,observed_at_ms:time,
            trials:(0..12).map(|i|Trial{case:i/3,repetition:i%3,
                outcome:Outcome::Correct,elapsed_ms:elapsed,peak_rss_mib:700,
                offload_observed:offload}).collect()}
    }
    #[test]
    fn engine_evidence_survives_restart_and_failure_pv51_cross_profile() {
        let dir=std::env::temp_dir().join(format!("triade-pv51-{}-{}",std::process::id(),
            std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).unwrap().as_nanos()));
        std::fs::create_dir(&dir).unwrap();
        let path=dir.join("evidence.db");
        let cpu=key(Engine::Cpu,"baseline");
        let gpu=key(Engine::OpenCl,"full");
        let partial=key(Engine::OpenCl,"partial");
        let npu=key(Engine::Npu,"safe");
        let keys=[cpu.clone(),gpu.clone(),npu.clone()];
        let sample=Sample{sampled_at_ms:100,available_mib:4096,thermal:0,
            battery_percent:80,power:Power::External,low_memory:false};
        let select=|j:&EvidenceJournal|j.snapshot().unwrap().recommend(
            &cpu.context,&keys,100,sample,true,false).unwrap().key.engine;
        {
            let mut j=EvidenceJournal::open(&path,"pv51").unwrap();
            j.append("cpu",batch(cpu.clone(),10,1000)).unwrap();
            j.append("gpu",batch(gpu.clone(),10,500)).unwrap();
            j.append("npu",batch(npu.clone(),10,700)).unwrap();
            assert_eq!(select(&j),Engine::OpenCl);
            let mut fatal=batch(partial.clone(),20,500);
            fatal.trials[0].outcome=Outcome::Crash;
            j.append("fatal",fatal).unwrap();
            assert_eq!(select(&j),Engine::Npu);
            let mut incomplete=batch(partial.clone(),30,500);
            incomplete.trials.truncate(1);
            j.append("incomplete",incomplete).unwrap();
            j.append("other-profile",batch(gpu.clone(),40,400)).unwrap();
        }
        {
            let mut j=EvidenceJournal::open(&path,"pv51").unwrap();
            assert!(j.integrity().unwrap());
            assert_eq!(j.count().unwrap(),6);
            assert_eq!(select(&j),Engine::Npu);
            j.append("recovery",batch(partial,50,500)).unwrap();
        }
        {
            let j=EvidenceJournal::open(&path,"pv51").unwrap();
            assert_eq!(j.count().unwrap(),7);
            assert!(j.integrity().unwrap());
            assert_eq!(select(&j),Engine::OpenCl);
        }
        std::fs::remove_dir_all(dir).unwrap();
    }
}
