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

const LEARNING_SCHEMA:&str="
CREATE TABLE motor_hypotheses(
 id TEXT PRIMARY KEY CHECK(length(id) BETWEEN 1 AND 128),
 cpu TEXT NOT NULL REFERENCES receipts(ref),
 gpu TEXT NOT NULL REFERENCES receipts(ref),
 UNIQUE(cpu,gpu), CHECK(cpu<>gpu)
);
CREATE TABLE motor_assessments(
 id TEXT PRIMARY KEY REFERENCES motor_hypotheses(id),
 cpu TEXT NOT NULL REFERENCES receipts(ref),
 gpu TEXT NOT NULL REFERENCES receipts(ref),
 verdict TEXT NOT NULL CHECK(verdict IN ('supported-experimental','rejected-regression','rejected-no-gain')),
 CHECK(cpu<>gpu)
);
";
use triade_core::engine_learning::{Hypothesis,Assessment,Verdict,propose,assess};

fn get_receipt(conn:&Connection,reference:&str)->Result<Batch>{
    if !label(reference){return Err(Error::InvalidInput);}
    let payload:String=conn.query_row("SELECT payload FROM receipts WHERE ref=?1",[reference],|r|r.get(0))?;
    decode(&payload)
}
fn get_hypothesis(conn:&Connection,id:&str)->Result<Hypothesis>{
    if !label(id){return Err(Error::InvalidInput);}
    let (cpu,gpu):(String,String)=conn.query_row("SELECT cpu,gpu FROM motor_hypotheses WHERE id=?1",[id],|r|Ok((r.get(0)?,r.get(1)?)))?;
    propose(&cpu,&get_receipt(conn,&cpu)?,&gpu,&get_receipt(conn,&gpu)?)
        .map_err(|_|Error::Conflict)?.ok_or(Error::Conflict)
}
fn verdict_name(v:Verdict)->&'static str{
    match v{Verdict::SupportedExperimental=>"supported-experimental",
        Verdict::RejectedRegression=>"rejected-regression",Verdict::RejectedNoGain=>"rejected-no-gain"}
}
fn get_assessment(conn:&Connection,id:&str)->Result<Option<Assessment>>{
    use rusqlite::OptionalExtension;
    let row:Option<(String,String,String)>=conn.query_row(
        "SELECT cpu,gpu,verdict FROM motor_assessments WHERE id=?1",[id],
        |r|Ok((r.get(0)?,r.get(1)?,r.get(2)?))).optional()?;
    let h=get_hypothesis(conn,id)?;
    let Some((cpu,gpu,saved))=row else{return Ok(None);};
    let report=assess(&h,&cpu,&get_receipt(conn,&cpu)?,&gpu,&get_receipt(conn,&gpu)?)
        .map_err(|_|Error::Conflict)?;
    if verdict_name(report.verdict)!=saved{return Err(Error::Conflict);}
    Ok(Some(report))
}
fn verify_learning(conn:&Connection)->Result<()>{
    let n:i64=conn.query_row("SELECT count(*) FROM motor_hypotheses",[],|r|r.get(0))?;
    let m:i64=conn.query_row("SELECT count(*) FROM motor_assessments",[],|r|r.get(0))?;
    if n>32||m>n{return Err(Error::Conflict);}
    let mut fk=conn.prepare("PRAGMA foreign_key_check")?;
    if fk.query([])?.next()?.is_some(){return Err(Error::Conflict);}
    let mut stmt=conn.prepare("SELECT id FROM motor_hypotheses ORDER BY id LIMIT 33")?;
    let ids=stmt.query_map([],|r|r.get::<_,String>(0))?.collect::<std::result::Result<Vec<_>,_>>()?;
    for id in ids{get_assessment(conn,&id)?;}
    Ok(())
}


const METABOLIC_SCHEMA:&str="
CREATE TABLE motor_telemetry(
 ref TEXT PRIMARY KEY REFERENCES receipts(ref),
 payload TEXT NOT NULL CHECK(length(CAST(payload AS BLOB)) BETWEEN 1 AND 2048)
);
";
/// Versioned optional device-wide summaries, indexed by exact trial slot.
fn validate_telemetry(payload:&str,batch:&Batch)->Result<usize>{
    if payload.len()>2048||!payload.is_ascii()||batch.key.context.environment!=Environment::SoftwareLab||batch.stage!=Stage::Inference{return Err(Error::InvalidInput);}
    let mut lines=payload.split('\n');
    if lines.next()!=Some("metabolic-v1"){return Err(Error::InvalidInput);}
    let mut previous=None;let mut count=0;
    for line in lines{
        let (slot,values)=line.split_once(':').ok_or(Error::InvalidInput)?;
        let i:usize=num(slot)?;
        if i.to_string()!=slot||i>=batch.trials.len()||i>=12||previous.is_some_and(|p|i<=p){return Err(Error::InvalidInput);}
        let trial=&batch.trials[i];
        if usize::from(trial.case)*3+usize::from(trial.repetition)!=i||!matches!(trial.outcome,Outcome::Correct|Outcome::Incorrect){return Err(Error::InvalidInput);}
        let a:Vec<i64>=values.split(',').map(num).collect::<Result<_>>()?;
        if a.len()!=17||a.iter().map(|v|v.to_string()).collect::<Vec<_>>().join(",")!=values{return Err(Error::InvalidInput);}
        let between=|v:i64,lo:i64,hi:i64|v>=lo&&v<=hi;
        if !between(a[0],2,192)||!between(a[1],1,190000)||!between(a[2],1,5000.min(a[1]))||!between(a[3],0,1048576)
            ||!between(a[4],0,6)||!between(a[6],0,6)||!between(a[5],a[4].max(a[6]),6)
            ||!((a[7]==-1&&a[8]==-1&&a[9]==-1)||(between(a[7],0,1000)&&between(a[9],0,1000)&&between(a[8],a[7].max(a[9]),1000)))
            ||!between(a[10],0,100)||!between(a[11],0,100)||!between(a[12],0,1)||!between(a[13],0,1)||!between(a[16],0,1)
            ||(a[16]==1&&(a[12]!=0||a[13]!=0))||(a[16]==0&&(a[14]!=-1||a[15]!=-1))
            ||!between(a[14],-1,1_000_000_000_000)||!between(a[15],-1,100_000_000){return Err(Error::InvalidInput);}
        previous=Some(i);count+=1;
    }
    if count==0{return Err(Error::InvalidInput);}
    Ok(count)
}
fn verify_metabolic(conn:&Connection)->Result<()>{
    let mut stmt=conn.prepare("SELECT ref,payload FROM motor_telemetry ORDER BY ref LIMIT 129")?;
    let mut rows=stmt.query([])?;let mut count=0;
    while let Some(row)=rows.next()?{
        count+=1;if count>LIMIT{return Err(Error::Conflict);}
        let reference:String=row.get(0)?;let payload:String=row.get(1)?;
        validate_telemetry(&payload,&get_receipt(conn,&reference)?)?;
    }
    Ok(())
}


/// Read-only observational comparison; never a physical certificate.
/// Energy is whole-device and only compared as an observed counter delta.
#[derive(Clone,Debug,PartialEq,Eq)]
pub struct MetabolicAssessment{
    pub conditions_match:bool,
    pub latency_supported:bool,
    pub thermal_regression:bool,
    pub available_ram_regression:bool,
    pub device_energy_delta_nwh:Option<(u64,u64)>,
}
fn compare_metabolic(cpu:&Batch,gpu:&Batch,c:&str,g:&str)->Result<MetabolicAssessment>{
    if cpu.key.context!=gpu.key.context||cpu.key.engine!=Engine::Cpu||gpu.key.engine!=Engine::VulkanSystem
        ||cpu.key.profile!="cpu"||gpu.key.profile!="safe-12"
        ||!triade_core::engine_evidence::inference_batch_complete(cpu)
        ||!triade_core::engine_evidence::inference_batch_complete(gpu){return Err(Error::InvalidInput);}
    if validate_telemetry(c,cpu)?!=12||validate_telemetry(g,gpu)?!=12{return Err(Error::InvalidInput);}
    let rows=|s:&str|->Result<Vec<Vec<i64>>>{
        s.lines().skip(1).map(|line|{
            let (_,v)=line.split_once(':').ok_or(Error::InvalidInput)?;
            v.split(',').map(num).collect::<Result<Vec<i64>>>()
        }).collect()
    };
    let a=rows(c)?;let b=rows(g)?;
    let mut matched=true;let mut thermal=false;let mut ram=false;let mut energy=true;
    let mut totals=(0u64,0u64);
    for (x,y) in a.iter().zip(&b){
        // Require matching thermal start, battery temperature within 2C,
        // battery level within 5 points, continuously unplugged observations.
        // The recorded minimum RAM is NOT an initial RAM baseline.
        matched &= x[4]==y[4]&&x[7]>=0&&y[7]>=0&&(x[7]-y[7]).abs()<=20
            &&(x[10]-y[10]).abs()<=5&&x[16]==1&&y[16]==1;
        thermal |= y[5]>x[5]||(x[8]>=0&&y[8]>=0&&y[8]-y[7]>x[8]-x[7]+20);
        ram |= y[3]<x[3].saturating_sub(256);
        energy &= x[14]>0&&y[14]>0;
        if x[14]>0&&y[14]>0{totals.0+=x[14] as u64;totals.1+=y[14] as u64;}
    }
    let latency=propose("comparison-cpu",cpu,"comparison-gpu",gpu).map_err(|_|Error::InvalidInput)?.is_some();
    Ok(MetabolicAssessment{conditions_match:matched,latency_supported:latency,
        thermal_regression:thermal,available_ram_regression:ram,
        device_energy_delta_nwh:if matched&&energy{Some(totals)}else{None}})
}

pub(crate) struct EvidenceJournal{conn:Connection}
impl EvidenceJournal{
    pub(crate) fn open(path:&Path,scope:&str)->Result<Self>{
        if !label(scope){return Err(Error::InvalidInput);}
        let mut conn=Connection::open(path)?;
        conn.busy_timeout(Duration::from_secs(5))?;
        conn.pragma_update(None,"foreign_keys",true)?;
        let tx=conn.transaction_with_behavior(TransactionBehavior::Immediate)?;
        let app:i32=tx.query_row("PRAGMA application_id",[],|r|r.get(0))?;
        let version:i32=tx.query_row("PRAGMA user_version",[],|r|r.get(0))?;
        let count:i64=tx.query_row("SELECT count(*) FROM sqlite_schema WHERE name NOT LIKE 'sqlite_%'",[],|r|r.get(0))?;
        if app==0&&version==0&&count==0{
            tx.pragma_update(None,"application_id",APP_ID)?;
            tx.pragma_update(None,"user_version",1)?;
            tx.execute_batch(SCHEMA)?;
            tx.execute("INSERT INTO identity VALUES(1,?1)",[scope])?;
        }else if app!=APP_ID||!(1..=3).contains(&version){return Err(Error::ForeignDatabase);}
        let saved:String=tx.query_row("SELECT scope FROM identity WHERE id=1",[],|r|r.get(0))?;
        if saved!=scope{return Err(Error::NotOwner);}
        replay(&tx)?;
        if version<2{
            tx.execute_batch(LEARNING_SCHEMA)?;
            tx.pragma_update(None,"user_version",2)?;
        }
        verify_learning(&tx)?;
        if version<3{tx.execute_batch(METABOLIC_SCHEMA)?;tx.pragma_update(None,"user_version",3)?;}
        verify_metabolic(&tx)?;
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
                else if batch.key.context.environment==Environment::PhysicalDevice && triade_core::engine_evidence::inference_batch_complete(&batch){EpisodeOutcome::Verified}
                else{EpisodeOutcome::Observed};
            episodes.push(Episode{key:format!("engine-evidence:{seq}"),reference,kind:EpisodeKind::EngineEvidence,outcome,
                topics:vec![engine.into(),environment.into(),stage.into(),batch.key.driver,batch.key.profile,batch.key.context.model_sha256],mission:None});
        }
        Ok(episodes)
    }
    pub(crate) fn persist_hypothesis(&mut self,id:&str,cpu:&str,gpu:&str)->Result<()>{
        if !label(id)||!label(cpu)||!label(gpu){return Err(Error::InvalidInput);}
        let tx=self.conn.transaction_with_behavior(TransactionBehavior::Immediate)?;
        replay(&tx)?;verify_learning(&tx)?;
        let n:i64=tx.query_row("SELECT count(*) FROM motor_hypotheses",[],|r|r.get(0))?;
        if n>=32{return Err(Error::Conflict);}
        propose(cpu,&get_receipt(&tx,cpu)?,gpu,&get_receipt(&tx,gpu)?)
            .map_err(|_|Error::InvalidInput)?.ok_or(Error::InvalidInput)?;
        tx.execute("INSERT INTO motor_hypotheses VALUES(?1,?2,?3)",params![id,cpu,gpu])?;
        tx.commit()?;Ok(())
    }
    pub(crate) fn persist_assessment(&mut self,id:&str,cpu:&str,gpu:&str)->Result<Assessment>{
        let tx=self.conn.transaction_with_behavior(TransactionBehavior::Immediate)?;
        replay(&tx)?;verify_learning(&tx)?;
        let h=get_hypothesis(&tx,id)?;
        let a=assess(&h,cpu,&get_receipt(&tx,cpu)?,gpu,&get_receipt(&tx,gpu)?)
            .map_err(|_|Error::InvalidInput)?;
        tx.execute("INSERT INTO motor_assessments VALUES(?1,?2,?3,?4)",params![id,cpu,gpu,verdict_name(a.verdict)])?;
        tx.commit()?;Ok(a)
    }
    /// A bounded, recoverable handoff: outstanding hypotheses are the queue.
    /// Earliest pending proposal and first later matching receipts only.
    /// Incomplete evidence blocks rather than searching for a favorable batch.
    pub(crate) fn motor_learning_step(&mut self)->Result<String>{
        use rusqlite::OptionalExtension;
        let tx=self.conn.transaction_with_behavior(TransactionBehavior::Immediate)?;
        replay(&tx)?;verify_learning(&tx)?;
        let pending:Option<(String,String,String)>=tx.query_row(
            "SELECT h.id,h.cpu,h.gpu FROM motor_hypotheses h LEFT JOIN motor_assessments a ON a.id=h.id WHERE a.id IS NULL ORDER BY h.rowid LIMIT 1",
            [],|r|Ok((r.get(0)?,r.get(1)?,r.get(2)?))).optional()?;
        let Some((id,cpu_ref,gpu_ref))=pending else{return Ok("idle".into());};
        let cpu=get_receipt(&tx,&cpu_ref)?;
        let gpu=get_receipt(&tx,&gpu_ref)?;
        let h=propose(&cpu_ref,&cpu,&gpu_ref,&gpu).map_err(|_|Error::Conflict)?.ok_or(Error::Conflict)?;
        let end=cpu.observed_at_ms.max(gpu.observed_at_ms);
        let mut c2=None;
        let mut g2=None;
        {
            let mut stmt=tx.prepare("SELECT ref,payload FROM receipts ORDER BY seq LIMIT 128")?;
            let mut rows=stmt.query([])?;
            while let Some(row)=rows.next()?{
                let reference:String=row.get(0)?;
                let b=decode(&row.get::<_,String>(1)?)?;
                if b.observed_at_ms<=end||b.stage!=Stage::Inference{continue;}
                if c2.is_none()&&b.key==cpu.key{c2=Some((reference.clone(),b.clone()));}
                if g2.is_none()&&b.key==gpu.key{g2=Some((reference,b));}
                if c2.is_some()&&g2.is_some(){break;}
            }
        }
        let (Some((cr,cb)),Some((gr,gb)))=(c2,g2) else{return Ok(format!("waiting:{id}"));};
        let report=match assess(&h,&cr,&cb,&gr,&gb){
            Ok(a)=>a,
            Err(triade_core::engine_learning::Error::Incomplete)=>return Ok(format!("blocked-incomplete:{id}")),
            Err(_)=>return Err(Error::Conflict),
        };
        tx.execute("INSERT INTO motor_assessments VALUES(?1,?2,?3,?4)",params![id,cr,gr,verdict_name(report.verdict)])?;
        tx.commit()?;
        Ok(format!("evaluated:{id}:{}",verdict_name(report.verdict)))
    }
    pub(crate) fn learning_assessment(&self,id:&str)->Result<Option<Assessment>>{
        replay(&self.conn)?;verify_learning(&self.conn)?;get_assessment(&self.conn,id)
    }
    /// 0 absent, 1 canonical summary matches, 2 reference conflict.
    /// Compare the durable representation, not raw worker output.
    /// Idempotent attachment, never changes original receipt or authority.
    pub(crate) fn attach_telemetry(&mut self,reference:&str,payload:&str)->Result<usize>{
        use rusqlite::OptionalExtension;
        let tx=self.conn.transaction_with_behavior(TransactionBehavior::Immediate)?;
        replay(&tx)?;verify_learning(&tx)?;verify_metabolic(&tx)?;
        let count=validate_telemetry(payload,&get_receipt(&tx,reference)?)?;
        let previous:Option<String>=tx.query_row("SELECT payload FROM motor_telemetry WHERE ref=?1",[reference],|r|r.get(0)).optional()?;
        if let Some(previous)=previous{
            if previous!=payload{return Err(Error::Conflict);}
            return Ok(count);
        }
        tx.execute("INSERT INTO motor_telemetry VALUES(?1,?2)",params![reference,payload])?;
        tx.commit()?;Ok(count)
    }
    pub(crate) fn compare_metabolic(&self,cpu:&str,gpu:&str)->Result<MetabolicAssessment>{
        if cpu==gpu{return Err(Error::InvalidInput);}
        replay(&self.conn)?;verify_learning(&self.conn)?;verify_metabolic(&self.conn)?;
        let c=get_receipt(&self.conn,cpu)?;let g=get_receipt(&self.conn,gpu)?;
        let payload=|r:&str|->Result<String>{Ok(self.conn.query_row(
            "SELECT payload FROM motor_telemetry WHERE ref=?1",[r],|row|row.get(0))?)};
        compare_metabolic(&c,&g,&payload(cpu)?,&payload(gpu)?)
    }
    pub(crate) fn telemetry_count(&self,reference:&str)->Result<usize>{
        use rusqlite::OptionalExtension;
        replay(&self.conn)?;verify_metabolic(&self.conn)?;
        let payload:Option<String>=self.conn.query_row("SELECT payload FROM motor_telemetry WHERE ref=?1",[reference],|r|r.get(0)).optional()?;
        match payload{Some(p)=>validate_telemetry(&p,&get_receipt(&self.conn,reference)?),None=>Ok(0)}
    }
    pub(crate) fn reconcile_summary(&self,reference:&str,mut candidate:Batch)->Result<i32>{
        use rusqlite::OptionalExtension;
        if !label(reference)||candidate.key.context.environment!=Environment::SoftwareLab{return Err(Error::InvalidInput);}
        replay(&self.conn)?;verify_learning(&self.conn)?;
        let saved:Option<String>=self.conn.query_row("SELECT payload FROM receipts WHERE ref=?1",[reference],|r|r.get(0)).optional()?;
        let Some(saved)=saved else{return Ok(0);};
        let existing=decode(&saved)?;
        candidate.observed_at_ms=existing.observed_at_ms;
        Ok(if encode(&candidate)==saved{1}else{2})
    }
    pub(crate) fn receipt(&self,reference:&str)->Result<Batch>{
        if !label(reference){return Err(Error::InvalidInput);}
        replay(&self.conn)?;
        let payload:String=self.conn.query_row("SELECT payload FROM receipts WHERE ref=?1",[reference],|r|r.get(0))?;
        decode(&payload)
    }
    pub(crate) fn snapshot(&self)->Result<EvidenceRegistry>{Ok(replay(&self.conn)?.0)}
    pub(crate) fn count(&self)->Result<i64>{Ok(replay(&self.conn)?.1)}
    pub(crate) fn integrity(&self)->Result<bool>{
        let sqlite:String=self.conn.query_row("PRAGMA integrity_check",[],|r|r.get(0))?;
        Ok(sqlite=="ok"&&replay(&self.conn).is_ok()&&verify_learning(&self.conn).is_ok()&&verify_metabolic(&self.conn).is_ok())
    }
}

#[cfg(test)]
mod migration_tests{
    use super::*;
    #[test]
    fn motor_journal_v1_migration_preserves_receipts(){
        use triade_core::diagnostic_receipt::{Backend,DiagnosticBatch};
        let p=std::env::temp_dir().join(format!("triade-motor-migration-{}-{}.db",std::process::id(),
            std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).unwrap().as_nanos()));
        let mut batch=DiagnosticBatch::new(Backend::Cpu,"fixture".into());
        batch.worker_lost(0,0,true).unwrap();
        let payload=encode(&batch.into_collector().finish(1).unwrap());
        {
            let conn=Connection::open(&p).unwrap();
            conn.execute_batch(SCHEMA).unwrap();
            conn.pragma_update(None,"application_id",APP_ID).unwrap();
            conn.pragma_update(None,"user_version",1).unwrap();
            conn.execute("INSERT INTO identity VALUES(1,'lab')",[]).unwrap();
            conn.execute("INSERT INTO receipts VALUES(1,'old-receipt',?1)",[&payload]).unwrap();
        }
        assert!(EvidenceJournal::open(&p,"wrong").is_err());
        {
            let conn=Connection::open(&p).unwrap();
            assert_eq!(conn.query_row("PRAGMA user_version",[],|r|r.get::<_,i32>(0)).unwrap(),1);
        }
        {
            let journal=EvidenceJournal::open(&p,"lab").unwrap();
            assert_eq!(journal.conn.query_row("PRAGMA user_version",[],|r|r.get::<_,i32>(0)).unwrap(),3);
            assert_eq!(journal.count().unwrap(),1);
            assert_eq!(encode(&journal.receipt("old-receipt").unwrap()),payload);
            assert!(journal.integrity().unwrap());
        }
        std::fs::remove_file(&p).unwrap();
        println!("H64_MOTOR_MIGRATION_PASS v1_to_v3=true receipt_preserved=true wrong_scope_denied=true");
    }
}
