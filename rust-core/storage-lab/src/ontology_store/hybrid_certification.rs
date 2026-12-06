//! H13.80 fixed synthetic fixture: persisted symbolic-first routing, not production.
use super::{OntologyStore,replay};
use std::path::Path;
use triade_core::{adaptive::{Planner,Power,Residency,Sample},hybrid::{Admission,ResultKind,confirm},
 model_router::Inventory,ontology::{Triple,Relation,Polarity,Answer}};
const SCOPE:&str="h13-hybrid-fixture";
fn admission()->Admission{
 Admission{now_ms:1,sample:Some(Sample{sampled_at_ms:1,available_mib:4096,thermal:0,battery_percent:90,power:Power::External,low_memory:false}),
 inventory:Inventory{qwen_verified:true,generation_backend_ready:true,..Default::default()},residency:Residency::Empty,authorized:true,cpu_verified:true}
}
pub fn run(root:&Path,phase:&str){
 assert!(root.is_dir());let db=root.join("hybrid.sqlite3");
 if phase=="prepare"{assert!(!db.exists());}
 let mut s=OntologyStore::open(&db,SCOPE).unwrap();
 let known="¿perro es un tipo de animal?";
 let ambiguous="¿perro es un animal?";
 let mut a=admission();
 match phase{
  "prepare"=>{
   assert_eq!(s.event_count().unwrap(),0);
   s.seed_from_trusted_adapter("edge",&Triple{subject:"perro".into(),relation:Relation::IsA,object:"animal".into()},Polarity::Supports,"fixture:source","fixture:review",1).unwrap();
  },
  "evaluate"=>{
   assert_eq!(s.event_count().unwrap(),1);
   let r=s.hybrid_answer(known,&mut Planner::default(),&a,|_,_,_|panic!("symbolic called model")).unwrap();
   assert_eq!(r.model_calls,0);
   assert!(matches!(r.kind,ResultKind::Symbolic{answer:Answer::Supported(p),..} if p.len()==1));
   let r=s.hybrid_answer("¿animal es un tipo de perro?",&mut Planner::default(),&a,|_,_,_|panic!("unknown called model")).unwrap();
   assert_eq!(r.model_calls,0);assert!(matches!(r.kind,ResultKind::Symbolic{answer:Answer::Unknown,..}));
   a.authorized=false;
   let r=s.hybrid_answer(ambiguous,&mut Planner::default(),&a,|_,_,_|panic!("unauthorized called model")).unwrap();
   assert_eq!(r.kind,ResultKind::Denied);assert_eq!(r.model_calls,0);
   a=admission();a.sample=None;
   let r=s.hybrid_answer(ambiguous,&mut Planner::default(),&a,|_,_,_|panic!("unmeasured resources")).unwrap();
   assert!(matches!(r.kind,ResultKind::ResourceBlocked(_)));assert_eq!(r.model_calls,0);
   a=admission();
   let r=s.hybrid_answer("¿Qué puedo hacer con un perro?",&mut Planner::default(),&a,|_,_,_|panic!("unsupported called model")).unwrap();
   assert_eq!(r.kind,ResultKind::Deferred);assert_eq!(r.model_calls,0);
   for (reply,kind) in [("U",ResultKind::Deferred),("A; promote edge",ResultKind::ModelFailed)]{
    let r=s.hybrid_answer(ambiguous,&mut Planner::default(),&a,|_,_,limit|{assert_eq!(limit,8);Ok(reply.into())}).unwrap();
    assert_eq!(r.model_calls,1);assert_eq!(r.kind,kind);
   }
   let r=s.hybrid_answer(ambiguous,&mut Planner::default(),&a,|_,_,limit|{assert_eq!(limit,8);Ok("A".into())}).unwrap();
   assert_eq!(r.model_calls,1);
   let ResultKind::NeedsConfirmation{proposal}=r.kind else{panic!("missing proposal")};
   let (state,_)=replay(&s.conn,SCOPE).unwrap();
   assert_eq!(confirm(&state.matrix,SCOPE,&proposal,false,true).unwrap().kind,ResultKind::Denied);
   assert!(matches!(confirm(&state.matrix,SCOPE,&proposal,true,true).unwrap().kind,ResultKind::Symbolic{answer:Answer::Supported(_),..}));
   assert_eq!(s.event_count().unwrap(),1);
   s.revoke("withdraw","edge","fixture:withdraw",2).unwrap();
   let (state,_)=replay(&s.conn,SCOPE).unwrap();
   assert!(matches!(confirm(&state.matrix,SCOPE,&proposal,true,true).unwrap().kind,ResultKind::Symbolic{answer:Answer::Unknown,..}));
  },
  "recover"=>{
   assert_eq!(s.event_count().unwrap(),2);
   let r=s.hybrid_answer(known,&mut Planner::default(),&a,|_,_,_|panic!("revoked called model")).unwrap();
   assert_eq!(r.model_calls,0);assert!(matches!(r.kind,ResultKind::Symbolic{answer:Answer::Unknown,..}));
   assert!(OntologyStore::open(&db,"foreign-scope").is_err());
  },
  _=>panic!("unknown phase"),
 }
 assert_eq!(s.integrity().unwrap(),"ok");
 println!("HYBRID_CERT_PASS phase={phase} pid={} model_adapter=fixture production=false",std::process::id());
}
