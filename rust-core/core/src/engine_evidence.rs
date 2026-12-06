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
/// Trusted adapter's current admission observation; not a device attestation.
#[derive(Clone,Debug)]
pub struct Admission{
    pub key:Key,
    pub checked_at_ms:u64,
    pub approved:bool,
}
#[derive(Default)]
pub struct EvidenceRegistry{latest:Vec<Batch>}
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
        if let Some(old)=self.latest.iter_mut().find(|b|b.key==batch.key&&b.stage==batch.stage){
            if batch.observed_at_ms<=old.observed_at_ms{return Err(Reject::Older);}
            *old=batch;return Ok(());
        }
        if self.latest.len()>=MAX_PROFILES{return Err(Reject::Capacity);}
        self.latest.push(batch);Ok(())
    }
    /// Separate admission from measured performance. Denied, missing, stale
    /// and conflicting observations exclude the exact engine key. Central
    /// still must independently authorize execution. No activation or I/O.
    pub fn recommend_admitted(&self,context:&Context,current:&[Key],admission:&[Admission],
                              now:u64,sample:Sample,authorized:bool,busy:bool)
                              ->Result<Advice,Reject>{
        if !authorized{return Err(Reject::Unauthorized);}
        if current.len()>MAX_PROFILES||admission.len()>MAX_PROFILES{return Err(Reject::Invalid);}
        let admitted:Vec<Key>=current.iter().filter(|key|{
            let mut matches=admission.iter().filter(|a|&a.key==*key);
            matches.next().is_some_and(|a|a.approved&&a.checked_at_ms!=0&&
                a.checked_at_ms<=now&&now-a.checked_at_ms<=5000)&&matches.next().is_none()
        }).cloned().collect();
        self.recommend(context,&admitted,now,sample,authorized,busy)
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
            .filter_map(|b|summarize(b,now))
            .filter(|a|a.peak_rss_mib.checked_add(1536).is_some_and(|n|n<=sample.available_mib)).collect();
        let cpu=candidates.iter().filter(|a|a.key.engine==Engine::Cpu).min_by_key(|a|a.median_ms)
            .ok_or(Reject::NoBaseline)?;
        // Without comparable energy evidence use CPU on battery. On power,
        // require >=15% latency benefit and measured RSS budget. RSS does not
        // capture all accelerator memory; runtime governor remains mandatory.
        if sample.power==Power::Battery{return Ok(cpu.clone());}
        let baseline=self.latest.iter().find(|b|b.stage==Stage::Inference&&b.key==cpu.key)
            .ok_or(Reject::NoBaseline)?;
        let medians=|b:&Batch|{
            let mut by_case=[[0u64;3];4];
            for t in &b.trials{by_case[t.case as usize][t.repetition as usize]=t.elapsed_ms;}
            for group in &mut by_case{group.sort_unstable();}
            by_case.map(|group|group[1])
        };
        let cpu_cases=medians(baseline);
        // Every case must improve. A global median can conceal a slow or
        // incompatible workload. Only complete, already validated batches
        // enter this closure; compute evidence never reaches it.
        Ok(candidates.iter().filter(|a|a.key.engine!=Engine::Cpu&&a.median_ms*100<=cpu.median_ms*85)
            .filter(|a|self.latest.iter().find(|b|b.stage==Stage::Inference&&b.key==a.key)
                .is_some_and(|b|medians(b).iter().zip(cpu_cases).all(|(gpu,cpu)|gpu*100<=cpu*85)))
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
    fn global_median_cannot_hide_case_regression(){
        let cpu=key(Engine::Cpu,Environment::PhysicalDevice);
        let gpu=key(Engine::VulkanSystem,Environment::PhysicalDevice);
        let mut r=EvidenceRegistry::default();
        r.record(batch(cpu.clone(),1000,10)).unwrap();
        let mut mixed=batch(gpu.clone(),600,20);
        for t in mixed.trials.iter_mut().filter(|t|t.case==3){t.elapsed_ms=1100;}
        r.record(mixed).unwrap();
        let keys=[cpu.clone(),gpu.clone()];
        assert_eq!(r.recommend(&cpu.context,&keys,100,sample(),true,false).unwrap().key.engine,Engine::Cpu);
        r.record(batch(gpu.clone(),850,30)).unwrap();
        assert_eq!(r.recommend(&cpu.context,&keys,100,sample(),true,false).unwrap().key.engine,Engine::VulkanSystem);
        r.record(batch(gpu.clone(),851,40)).unwrap();
        assert_eq!(r.recommend(&cpu.context,&keys,100,sample(),true,false).unwrap().key.engine,Engine::Cpu);
    }
    #[test]
    fn admission_is_independent_of_speed_and_fails_closed(){
        let cpu=key(Engine::Cpu,Environment::PhysicalDevice);
        let vulkan=key(Engine::VulkanSystem,Environment::PhysicalDevice);
        let turnip=key(Engine::VulkanTurnip,Environment::PhysicalDevice);
        let mut r=EvidenceRegistry::default();
        r.record(batch(cpu.clone(),1000,10)).unwrap();
        r.record(batch(vulkan.clone(),800,10)).unwrap();
        r.record(batch(turnip.clone(),100,10)).unwrap();
        let keys=[cpu.clone(),vulkan.clone(),turnip.clone()];
        let mut admission=vec![
            Admission{key:cpu.clone(),checked_at_ms:90,approved:true},
            Admission{key:vulkan.clone(),checked_at_ms:90,approved:true},
            Admission{key:turnip.clone(),checked_at_ms:90,approved:false},
        ];
        let select=|a:&[Admission]|r.recommend_admitted(&cpu.context,&keys,a,100,sample(),true,false)
            .map(|x|x.key.engine);
        assert_eq!(select(&admission),Ok(Engine::VulkanSystem));
        admission[1].checked_at_ms=101;
        assert_eq!(select(&admission),Ok(Engine::Cpu));
        admission[1].checked_at_ms=90;
        admission.push(Admission{key:vulkan,checked_at_ms:91,approved:false});
        assert_eq!(select(&admission),Ok(Engine::Cpu));
        admission[0].approved=false;
        assert_eq!(select(&admission),Err(Reject::NoBaseline));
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
