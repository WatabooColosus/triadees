//! H13.81: experience references and reconstructed learning demands.
//! Observations are fixed trusted test inputs, not persisted user conversations.
use std::path::Path;
use triade_core::{ontology::{Triple,Relation,Polarity,Answer},
 ontology_qualia::{Action,Target},trainer::{Case,Expected,IndependentEvidence}};
use triade_storage_lab::ontology_store::OntologyStore;
fn t(a:&str,b:&str)->Triple{Triple{subject:a.into(),relation:Relation::IsA,object:b.into()}}
fn obs()->Vec<(String,Triple)>{vec![("obs1".into(),t("a","c")),("obs2".into(),t("a","c"))]}
fn main(){
 let args:Vec<_>=std::env::args().collect();assert_eq!(args.len(),3);
 let root=Path::new(&args[1]);assert!(root.is_dir());let phase=&args[2];
 for mode in ["valid","regression","mismatch"]{
  let db=root.join(format!("{mode}.sqlite3"));let mut s=OntologyStore::open(&db,mode).unwrap();
  match phase.as_str(){
   "observe"=>{
    assert_eq!(s.event_count().unwrap(),0);
    s.seed_from_trusted_adapter("seed",&t("b","c"),Polarity::Supports,"fixture:seed","fixture:review",1).unwrap();
    s.propose("r1","creator:source",2,"C\ta\ta\nC\td\td\nH\ta\tis-a\tb\tsupports").unwrap();
    assert!(s.qualia_missions(&obs()[..1]).unwrap().is_empty());
    assert!(s.qualia_missions(&[obs()[0].clone(),obs()[0].clone()]).is_err());
    let m=s.qualia_missions(&obs()).unwrap();
    assert_eq!(m.len(),1);assert_eq!(m[0].action,Action::Research);
    assert_eq!(m[0].target,Target::Query(t("a","c")));assert_eq!(m[0].observations,2);
    assert_eq!(m[0].priority,52);assert_eq!(m[0].evidence_refs,vec!["obs2".to_owned(),"obs1".to_owned()]);
   }
   "learn"=>{
    assert_eq!(s.event_count().unwrap(),2);
    assert_eq!(s.qualia_missions(&obs()).unwrap()[0].action,Action::Research);
    let e=[IndependentEvidence{claim_id:"r1:hyp:2".into(),triple:t("a","b"),polarity:if mode=="mismatch"{Polarity::Refutes}else{Polarity::Supports},reference:"assessor:independent".into()}];
    let c=[Case{id:"direct".into(),query:t("a","b"),expected:Expected::Supported},
     Case{id:"transfer".into(),query:t("a","c"),expected:if mode=="regression"{Expected::Unknown}else{Expected::Supported}},
     Case{id:"control".into(),query:t("a","d"),expected:Expected::Unknown}];
    let r=s.assess_from_trusted_adapter("r1",3,&e,&c).unwrap();
    assert!(r.starts_with(match mode{"valid"=>"ImprovedExperimental:","regression"=>"RegressionRollback:",_=>"EvidenceMismatch:"}));
   }
   "recover"|"recheck"=>{
    let n=if phase=="recheck"&&mode=="valid"{4}else{3};
    assert_eq!(s.event_count().unwrap(),n);
    let m=s.qualia_missions(&obs()).unwrap();
    match mode{
     "valid" if phase=="recover"=>{
      assert!(m.is_empty());assert!(matches!(s.query(&t("a","c")).unwrap(),Answer::Supported(_)));
      s.revoke("withdraw","r1:hyp:2","fixture:withdraw",4).unwrap();
     }
     "valid"=>{
      assert_eq!(m.len(),1);assert_eq!(m[0].action,Action::Research);
      assert_eq!(s.query(&t("a","c")).unwrap(),Answer::Unknown);
     }
     _=>{
      assert_eq!(m.len(),2);
      assert_eq!(m[0].action,if mode=="regression"{Action::ReviewRegression}else{Action::ReviewEvidence});
      assert_eq!(m[0].priority,if mode=="regression"{100}else{95});
      assert_eq!(m[0].target,Target::Assessment("r1".into()));
      assert_eq!(m[1].action,Action::Research);
      assert_eq!(s.query(&t("a","c")).unwrap(),Answer::Unknown);
     }
    }
   }
   _=>panic!("unknown phase"),
  }
  assert_eq!(s.integrity().unwrap(),"ok");
  println!("QUALIA_CERT_PASS phase={phase} mode={mode} pid={} observation_adapter=fixture production=false",std::process::id());
 }
}
