//! H13.82 deterministic admission policy plus real bounded diagnostic.
use std::path::Path;
use triade_core::{adaptive::{Backend,BackendEvidence,Demand,Plan,Planner,Power,Reason,Residency,Sample},model_router::{Inventory,Model,Role}};
use triade_storage_lab::{life::{Health,Ledger},metabolism,Store};
fn sample(t:u64)->Sample{Sample{sampled_at_ms:t,available_mib:4096,thermal:0,battery_percent:90,power:Power::External,low_memory:false}}
fn demand(role:Role)->Demand{Demand{role,model_peak_extra_mib:512,backends:BackendEvidence{cpu_inference_verified:true,..Default::default()}}}
fn inv()->Inventory{Inventory{qwen_verified:true,nomic_verified:true,generation_backend_ready:true,embedding_backend_ready:true}}
fn run(p:&mut Planner,t:u64,s:Sample,r:Residency,d:Demand)->Plan{p.plan(t,Some(s),r,Some(d),inv(),true,true)}
fn policy(){
 let d=demand(Role::Central);let empty=Residency::Empty;
 let active=Residency::Active{model:Model::Qwen,backend:Backend::Cpu};
 let idle=Residency::Idle{model:Model::Qwen,backend:Backend::Cpu,idle_since_ms:0};
 let load=Plan::Load{model:Model::Qwen,backend:Backend::Cpu};
 let mut p=Planner::default();
 assert_eq!(run(&mut p,0,sample(0),empty,d),load);
 assert_eq!(run(&mut p,1,sample(1),active,d),Plan::Hold);
 assert_eq!(run(&mut p,2,sample(2),idle,d),Plan::Reuse{model:Model::Qwen,backend:Backend::Cpu});
 assert_eq!(run(&mut p,3,sample(3),idle,demand(Role::Embedding)),Plan::Unload);
 assert_eq!(run(&mut p,4,sample(4),Residency::Unloading,demand(Role::Embedding)),Plan::AwaitTransition);
 assert_eq!(run(&mut p,5,sample(5),empty,demand(Role::Embedding)),Plan::Load{model:Model::Nomic,backend:Backend::Cpu});
 assert_eq!(run(&mut p,6,Sample{thermal:3,..sample(6)},active,d),Plan::PauseAtSafeBoundary(Reason::Thermal));
 for t in [1000,5000,9000]{assert_eq!(run(&mut p,t,sample(t),empty,d),Plan::Wait(Reason::Cooldown));}
 assert_eq!(run(&mut p,11000,sample(11000),empty,d),load);
 for (s,role,reason) in [
 (Sample{available_mib:400,..sample(0)},Role::Central,Reason::LowMemory),
 (Sample{available_mib:2000,..sample(0)},Role::Central,Reason::MemoryBudget),
 (Sample{power:Power::Battery,battery_percent:15,..sample(0)},Role::Central,Reason::LowBattery),
 (Sample{power:Power::Battery,..sample(0)},Role::Trainer,Reason::FormationOnBattery)]{
 assert_eq!(run(&mut Planner::default(),0,s,empty,demand(role)),Plan::Wait(reason));
 }
 assert_eq!(Planner::default().plan(0,None,empty,Some(d),inv(),true,true),Plan::Wait(Reason::MissingTelemetry));
 assert_eq!(run(&mut Planner::default(),6000,sample(0),empty,d),Plan::Wait(Reason::StaleTelemetry));
 assert_eq!(Planner::default().plan(0,Some(sample(0)),empty,Some(d),inv(),false,true),Plan::Wait(Reason::Unauthorized));
 let all=Demand{backends:BackendEvidence{cpu_inference_verified:true,vulkan_inference_verified:true,npu_inference_verified:false},..d};
 assert_eq!(run(&mut Planner::default(),0,sample(0),empty,all),Plan::Load{model:Model::Qwen,backend:Backend::Vulkan});
 assert_eq!(run(&mut Planner::default(),0,Sample{power:Power::Battery,..sample(0)},empty,all),load);
 assert_eq!(run(&mut Planner::default(),0,sample(0),empty,Demand{backends:BackendEvidence::default(),..d}),Plan::Wait(Reason::NoVerifiedBackend));
 assert_eq!(run(&mut Planner::default(),0,sample(0),Residency::Unknown,d),Plan::Wait(Reason::UnknownResidency));
 assert_eq!(Planner::default().plan(60000,Some(sample(60000)),idle,None,inv(),true,true),Plan::Unload);
}
fn main(){
 let a:Vec<_>=std::env::args().collect();assert_eq!(a.len(),3);
 let root=Path::new(&a[1]);assert!(root.is_dir());let phase=&a[2];
 match phase.as_str(){
 "policy"=>policy(),
 "bounded"|"recover"=>{
 let mut l=Ledger::open(&root.join("life.sqlite3")).unwrap();let mut q=Store::open(&root.join("queue.sqlite3")).unwrap();
 if phase=="bounded"{
 assert_eq!(l.inspect().unwrap(),(Health::Missing,0));
 assert!(metabolism::cycle(&mut l,&mut q,false).is_err());
 let r=metabolism::cycle(&mut l,&mut q,true).unwrap();
 assert_eq!((r.cycle,r.mission,r.result),(1,1,42));
 println!("METABOLIC_MEASURE elapsed_ms={} cpu_ticks={} rss_kib={} thermal=unknown inference=blocked",r.elapsed_ms,r.cpu_ticks,r.rss_kib);
 l.stop().unwrap();
 }else{
 assert_eq!(l.inspect().unwrap(),(Health::Stopped,1));
 assert_eq!(q.status("metabolic-lab",1).unwrap(),Some(("completed".into(),Some(42))));
 assert!(q.status("other",1).unwrap().is_none());
 assert!(q.status("metabolic-lab",2).unwrap().is_none());
 }
 assert_eq!(l.integrity().unwrap(),"ok");assert_eq!(q.integrity().unwrap(),"ok");
 },
 _=>panic!("unknown phase"),
 }
 println!("METABOLISM_CERT_PASS phase={phase} pid={} policy_telemetry=fixture production=false",std::process::id());
}
