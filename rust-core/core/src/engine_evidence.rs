//! Bounded experimental evidence policy. Trusted adapter inputs only.
//! No I/O, device attestation, runtime activation or permission grant.
use crate::adaptive::{Power,Sample};
const MAX_PROFILES:usize=16;
const MAX_AGE_MS:u64=7*24*60*60*1000;
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub enum Engine{Cpu,VulkanSystem,VulkanTurnip,OpenCl,Npu}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub enum Environment{SoftwareLab,PhysicalDevice}
#[derive(Clone,Debug,PartialEq,Eq)]
pub struct Context{
    pub environment:Environment,
    pub device:String,
    pub engine_revision:String,
    pub model_sha256:String,
    pub suite_revision:String,
    pub workload:String,
    pub context_tokens:u32,
}
#[derive(Clone,Debug,PartialEq,Eq)]
pub struct Key{
    pub context:Context,
    pub engine:Engine,
    pub driver:String,
    pub profile:String,
}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub enum Outcome{Correct,Incorrect,Crash,Timeout,Unavailable}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub enum Stage{Compute,Inference}
#[derive(Clone,Copy,Debug)]
pub struct Trial{
    pub case:u8,pub repetition:u8,pub outcome:Outcome,
    pub elapsed_ms:u64,pub peak_rss_mib:u64,
    pub offload_observed:bool,
}
#[derive(Clone,Debug)]
pub struct Batch{
    pub key:Key,pub stage:Stage,pub observed_at_ms:u64,
    pub trials:Vec<Trial>,
}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub enum Reject{Invalid,Capacity,Older,Unauthorized,Resources,NoBaseline}
#[derive(Clone,Debug,PartialEq,Eq)]
pub struct Advice{
    pub key:Key,pub median_ms:u64,pub peak_rss_mib:u64,
}
#[derive(Default)]
pub struct EvidenceRegistry{latest:Vec<Batch>, quarantined:Vec<Key>}
fn fatal_inference(b:&Batch)->bool{
    b.stage==Stage::Inference&&b.key.engine!=Engine::Cpu&&
    b.key.context.environment==Environment::PhysicalDevice&&
    b.trials.iter().any(|t|matches!(t.outcome,Outcome::Crash|Outcome::Timeout))
}
fn same_accelerator(a:&Key,b:&Key)->bool{
    a.engine==b.engine&&a.driver==b.driver&&a.context.environment==b.context.environment&&
    a.context.device==b.context.device&&a.context.engine_revision==b.context.engine_revision
}
fn label(s:&str)->bool{!s.is_empty()&&s.len()<=128&&s.bytes().all(|b|b.is_ascii_alphanumeric()||b"._:-".contains(&b))}
fn sha(s:&str,n:usize)->bool{s.len()==n&&s.bytes().all(|b|b.is_ascii_digit()||(b'a'..=b'f').contains(&b))}
fn valid_key(k:&Key)->bool{
    let c=&k.context;
    label(&c.device)&&sha(&c.engine_revision,40)&&sha(&c.model_sha256,64)&&
    label(&c.suite_revision)&&label(&c.workload)&&label(&k.driver)&&label(&k.profile)&&
    (128..=8192).contains(&c.context_tokens)
}
fn summarize(b:&Batch,now:u64)->Option<Advice>{
    if b.stage!=Stage::Inference||b.observed_at_ms>now||now-b.observed_at_ms>MAX_AGE_MS||b.trials.len()!=12{return None;}
    let mut seen=[false;12];let mut times=[0;12];let mut peak=0;
    for (i,t) in b.trials.iter().enumerate(){
        if t.case>=4||t.repetition>=3||t.outcome!=Outcome::Correct||
           !(1..=180_000).contains(&t.elapsed_ms)||!(1..=65_536).contains(&t.peak_rss_mib)||
           t.offload_observed!=(b.key.engine!=Engine::Cpu){return None;}
        let slot=t.case as usize*3+t.repetition as usize;
        if seen[slot]{return None;}
        seen[slot]=true;times[i]=t.elapsed_ms;peak=peak.max(t.peak_rss_mib);
    }
    times.sort_unstable();
    Some(Advice{key:b.key.clone(),median_ms:(times[5]+times[6])/2,peak_rss_mib:peak})
}
/// Historical inference batch completeness, not a current route recommendation.
pub fn inference_batch_complete(batch:&Batch)->bool{
    valid_key(&batch.key)&&batch.observed_at_ms!=0&&summarize(batch,batch.observed_at_ms).is_some()
}
impl EvidenceRegistry{
    /// Retain latest inference batch even when it fails. No partial upgrade
    /// from a compute receipt, no replay of older successful evidence.
    pub fn record(&mut self,batch:Batch)->Result<(),Reject>{
        if !valid_key(&batch.key)||batch.observed_at_ms==0||batch.trials.is_empty()||
           batch.trials.len()>12{return Err(Reject::Invalid);}
        let slot=self.latest.iter().position(|b|b.key==batch.key&&b.stage==batch.stage);
        if let Some(i)=slot{
            if batch.observed_at_ms<=self.latest[i].observed_at_ms{return Err(Reject::Older);}
        }else if self.latest.len()>=MAX_PROFILES{return Err(Reject::Capacity);}
        // Fatal inference is sticky across partial receipts. Only a newer,
        // complete correctness batch for the exact failing key clears it.
        // The marker is rebuilt deterministically when the journal replays.
        if fatal_inference(&batch){
            if !self.quarantined.contains(&batch.key){self.quarantined.push(batch.key.clone());}
        }else if inference_batch_complete(&batch){
            self.quarantined.retain(|k|k!=&batch.key);
        }
        if let Some(i)=slot{self.latest[i]=batch;}else{self.latest.push(batch);}
        Ok(())
    }
    /// Recommendations only; Central must independently authorize execution.
    /// Exact context and currently observed keys are required, so a driver,
    /// model, benchmark version or environment change invalidates evidence.
    pub fn recommend(&self,context:&Context,current:&[Key],now:u64,sample:Sample,
                     authorized:bool,busy:bool)->Result<Advice,Reject>{
        if !authorized{return Err(Reject::Unauthorized);}
        if busy||sample.sampled_at_ms>now||now-sample.sampled_at_ms>5000||
           sample.low_memory||sample.thermal>1||sample.battery_percent>100||
           (sample.power==Power::Battery&&sample.battery_percent<30){return Err(Reject::Resources);}
        if context.environment!=Environment::PhysicalDevice||current.len()>MAX_PROFILES{return Err(Reject::NoBaseline);}
        let candidates:Vec<_>=self.latest.iter().filter(|b|&b.key.context==context&&current.contains(&b.key))
            .filter(|b|!self.quarantined.iter().any(|k|same_accelerator(k,&b.key)))
            .filter_map(|b|summarize(b,now))
            .filter(|a|a.peak_rss_mib.checked_add(1536).is_some_and(|n|n<=sample.available_mib)).collect();
        let cpu=candidates.iter().filter(|a|a.key.engine==Engine::Cpu).min_by_key(|a|a.median_ms)
            .ok_or(Reject::NoBaseline)?;
        // Without comparable energy evidence use CPU on battery. On power,
        // require >=15% latency benefit and measured RSS budget. RSS does not
        // capture all accelerator memory; runtime governor remains mandatory.
        if sample.power==Power::Battery{return Ok(cpu.clone());}
        Ok(candidates.iter().filter(|a|a.key.engine!=Engine::Cpu&&a.median_ms*100<=cpu.median_ms*85)
            .min_by_key(|a|(a.median_ms,a.peak_rss_mib)).unwrap_or(cpu).clone())
    }
}
#[cfg(test)]
mod tests{
    use super::*;
    fn key(engine:Engine,env:Environment)->Key{
        Key{context:Context{environment:env,device:"fixture".into(),engine_revision:"a".repeat(40),
        model_sha256:"b".repeat(64),suite_revision:"four-v2".into(),workload:"generation".into(),context_tokens:1024},
        engine,driver:"driver-v1".into(),profile:"safe".into()}
    }
    fn batch(k:Key,ms:u64,time:u64)->Batch{
        let offload=k.engine!=Engine::Cpu;
        Batch{key:k,stage:Stage::Inference,observed_at_ms:time,
        trials:(0..12).map(|i|Trial{case:i/3,repetition:i%3,outcome:Outcome::Correct,
        elapsed_ms:ms,peak_rss_mib:700,offload_observed:offload}).collect()}
    }
    fn sample()->Sample{Sample{sampled_at_ms:100,available_mib:4096,thermal:0,battery_percent:80,power:Power::External,low_memory:false}}
    #[test]
    fn evidence_gates_and_failure_invalidation(){
        let cpu=key(Engine::Cpu,Environment::PhysicalDevice);
        let gpu=key(Engine::VulkanSystem,Environment::PhysicalDevice);
        let mut r=EvidenceRegistry::default();
        r.record(batch(cpu.clone(),1000,10)).unwrap();
        let mut compute=batch(gpu.clone(),300,10);compute.stage=Stage::Compute;
        r.record(compute).unwrap();
        let keys=[cpu.clone(),gpu.clone()];
        let select=|r:&EvidenceRegistry,s:Sample|r.recommend(&cpu.context,&keys,100,s,true,false).unwrap().key.engine;
        assert_eq!(select(&r,sample()),Engine::Cpu);
        r.record(batch(gpu.clone(),700,20)).unwrap();
        assert_eq!(select(&r,sample()),Engine::VulkanSystem);
        assert_eq!(select(&r,Sample{power:Power::Battery,..sample()}),Engine::Cpu);
        let mut failed=batch(gpu.clone(),600,30);failed.trials[0].outcome=Outcome::Crash;
        r.record(failed).unwrap();
        assert_eq!(select(&r,sample()),Engine::Cpu);
        assert_eq!(r.record(batch(gpu,500,20)),Err(Reject::Older));
    }
    #[test]
    fn pv51_fatal_accelerator_quarantine_survives_partial_and_cross_profile(){
        let cpu=key(Engine::Cpu,Environment::PhysicalDevice);
        let gpu=key(Engine::OpenCl,Environment::PhysicalDevice);
        let mut failing=gpu.clone();failing.profile="partial".into();
        let npu=key(Engine::Npu,Environment::PhysicalDevice);
        let mut r=EvidenceRegistry::default();
        r.record(batch(cpu.clone(),1000,10)).unwrap();
        r.record(batch(gpu.clone(),500,10)).unwrap();
        r.record(batch(npu.clone(),700,10)).unwrap();
        let keys=[cpu.clone(),gpu.clone(),npu.clone()];
        let select=|r:&EvidenceRegistry|r.recommend(&cpu.context,&keys,100,sample(),true,false).unwrap().key.engine;
        assert_eq!(select(&r),Engine::OpenCl);
        let mut failed=batch(failing.clone(),500,20);
        failed.trials[0].outcome=Outcome::Crash;
        r.record(failed).unwrap();
        assert_eq!(select(&r),Engine::Npu);
        let mut partial=batch(failing.clone(),500,30);partial.trials.truncate(1);
        r.record(partial).unwrap();
        assert_eq!(select(&r),Engine::Npu);
        r.record(batch(gpu.clone(),400,40)).unwrap();
        assert_eq!(select(&r),Engine::Npu);
        r.record(batch(failing,500,50)).unwrap();
        assert_eq!(select(&r),Engine::OpenCl);
    }
    #[test]
    fn pv52_incorrect_inference_never_earns_admission(){
        let cpu=key(Engine::Cpu,Environment::PhysicalDevice);
        let htp=key(Engine::Npu,Environment::PhysicalDevice);
        let mut r=EvidenceRegistry::default();
        r.record(batch(cpu.clone(),1000,10)).unwrap();
        r.record(batch(htp.clone(),500,10)).unwrap();
        let keys=[cpu.clone(),htp.clone()];
        let select=|r:&EvidenceRegistry|r.recommend(&cpu.context,&keys,100,sample(),true,false).unwrap().key.engine;
        assert_eq!(select(&r),Engine::Npu);
        let mut wrong=batch(htp.clone(),300,20);
        wrong.trials[0].outcome=Outcome::Incorrect;
        assert!(wrong.trials[0].offload_observed);
        assert!(!inference_batch_complete(&wrong));
        r.record(wrong).unwrap();
        assert_eq!(select(&r),Engine::Cpu);
        let mut incomplete=batch(htp.clone(),200,30);
        incomplete.trials.truncate(1);
        r.record(incomplete).unwrap();
        assert_eq!(select(&r),Engine::Cpu);
        r.record(batch(htp,700,40)).unwrap();
        assert_eq!(select(&r),Engine::Npu);
    }
    #[test]
    fn mismatch_duplicates_and_resources(){
        let cpu=key(Engine::Cpu,Environment::PhysicalDevice);
        let gpu=key(Engine::OpenCl,Environment::PhysicalDevice);
        let mut r=EvidenceRegistry::default();
        r.record(batch(cpu.clone(),1000,10)).unwrap();
        let mut dup=batch(gpu.clone(),500,10);dup.trials[1]=dup.trials[0];r.record(dup).unwrap();
        let keys=[cpu.clone(),gpu.clone()];
        assert_eq!(r.recommend(&cpu.context,&keys,100,sample(),true,false).unwrap().key.engine,Engine::Cpu);
        r.record(batch(gpu.clone(),500,20)).unwrap();
        let mut changed=gpu.clone();changed.driver="driver-v2".into();
        assert_eq!(r.recommend(&cpu.context,&[cpu.clone(),changed],100,sample(),true,false).unwrap().key.engine,Engine::Cpu);
        assert_eq!(r.recommend(&cpu.context,&keys,100,sample(),false,false),Err(Reject::Unauthorized));
        assert_eq!(r.recommend(&cpu.context,&keys,100,Sample{thermal:3,..sample()},true,false),Err(Reject::Resources));
        assert_eq!(r.recommend(&cpu.context,&keys,6000,sample(),true,false),Err(Reject::Resources));
        let lab=key(Engine::Cpu,Environment::SoftwareLab);
        r.record(batch(lab.clone(),300,10)).unwrap();
        assert_eq!(r.recommend(&lab.context,&[lab.clone()],100,sample(),true,false),Err(Reject::NoBaseline));
    }
}
