//! H13.79: synthetic persistent Creator -> Trainer admission and rollback.
use std::path::Path;
use triade_core::{ontology::{Triple,Relation,Polarity,Answer},trainer::{Case,Expected,IndependentEvidence}};
use triade_storage_lab::ontology_store::OntologyStore;
fn t(a:&str,b:&str)->Triple{Triple{subject:a.into(),relation:Relation::IsA,object:b.into()}}
fn cases(regression:bool)->Vec<Case>{vec![
 Case{id:"direct".into(),query:t("a","b"),expected:Expected::Supported},
 Case{id:"transfer".into(),query:t("a","c"),expected:if regression{Expected::Unknown}else{Expected::Supported}},
 Case{id:"control".into(),query:t("a","d"),expected:Expected::Unknown},
]}
fn main(){
 let args:Vec<_>=std::env::args().collect();assert_eq!(args.len(),3);
 let root=Path::new(&args[1]);assert!(root.is_dir());
 let phase=&args[2];
 for mode in ["valid","regression","mismatch","self-review"]{
  let db=root.join(format!("{mode}.sqlite3"));
  let mut s=OntologyStore::open(&db,mode).unwrap();
  match phase.as_str(){
   "propose"=>{
    assert_eq!(s.event_count().unwrap(),0);
    s.seed_from_trusted_adapter("seed",&t("b","c"),Polarity::Supports,"fixture:seed","fixture:review",1).unwrap();
    let receipt=s.propose("r1","creator:source",2,"C\ta\ta\nC\td\td\nH\ta\tis-a\tb\tsupports").unwrap();
    assert_eq!(receipt,"proposed=1:concepts=2:duplicates=0");
    assert_eq!(s.event_count().unwrap(),2);
    assert_eq!(s.query(&t("a","b")).unwrap(),Answer::Unknown);
   }
   "assess"=>{
    assert_eq!(s.event_count().unwrap(),2);
    let e=[IndependentEvidence{claim_id:"r1:hyp:2".into(),triple:t("a","b"),
       polarity:if mode=="mismatch"{Polarity::Refutes}else{Polarity::Supports},
       reference:if mode=="self-review"{"creator:source"}else{"assessor:independent"}.into()}];
    let result=s.assess_from_trusted_adapter("r1",3,&e,&cases(mode=="regression"));
    match mode{
     "valid"=>assert_eq!(result.unwrap(),"ImprovedExperimental:1/3/3:transfer=1/2:reviewed=1:regressions=0:model_calls=0"),
     "regression"=>assert_eq!(result.unwrap(),"RegressionRollback:2/2/3:transfer=0/2:reviewed=0:regressions=1:model_calls=0"),
     "mismatch"=>assert_eq!(result.unwrap(),"EvidenceMismatch:0/0/0:transfer=0/0:reviewed=0:regressions=0:model_calls=0"),
     _=>assert!(result.is_err()),
    }
   }
   "recover"=>{
    assert_eq!(s.event_count().unwrap(),if mode=="self-review"{2}else{3});
    if mode=="valid"{
     assert!(matches!(s.query(&t("a","c")).unwrap(),Answer::Supported(p) if p.len()==2 && p[0].review_ref=="assessor:independent"));
    }else{
     assert_eq!(s.query(&t("a","b")).unwrap(),Answer::Unknown);
     assert_eq!(s.query(&t("a","c")).unwrap(),Answer::Unknown);
    }
    assert_eq!(s.query(&t("a","d")).unwrap(),Answer::Unknown);
    assert!(OntologyStore::open(&db,"foreign-scope").is_err());
   }
   _=>panic!("unknown phase"),
  }
  assert_eq!(s.integrity().unwrap(),"ok");
  println!("NEURON_TEACHING_PASS phase={phase} mode={mode} pid={} synthetic=true production=false",std::process::id());
 }
}
