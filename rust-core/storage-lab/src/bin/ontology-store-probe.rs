use std::path::Path;
use triade_core::{ontology::{Triple,Relation,Polarity,Answer},trainer::{Case,Expected,IndependentEvidence}};
use triade_storage_lab::ontology_store::OntologyStore;
fn t(a:&str,b:&str)->Triple{Triple{subject:a.into(),relation:Relation::IsA,object:b.into()}}
fn main(){
    let args:Vec<String>=std::env::args().collect();
    assert_eq!(args.len(),3);
    let path=Path::new(&args[1]);
    let mut s=OntologyStore::open(path,"lab").unwrap();
    match args[2].as_str(){
        "propose"=>{
            assert_eq!(s.event_count().unwrap(),0);
            s.seed_from_trusted_adapter("seed",&t("b","c"),Polarity::Supports,"seed:source","seed:review",1).unwrap();
            s.propose("r1","creator:source",2,"C\ta\ta\nC\td\td\nH\ta\tis-a\tb\tsupports").unwrap();
            assert_eq!(s.query(&t("a","c")).unwrap(),Answer::Unknown);
            assert!(s.propose("bad","source:bad",3,"H\ta\tis-a\tmissing\tsupports").is_err());
            assert_eq!(s.event_count().unwrap(),2);
        }
        "assess"=>{
            assert_eq!(s.event_count().unwrap(),2);
            let e=[IndependentEvidence{claim_id:"r1:hyp:2".into(),triple:t("a","b"),polarity:Polarity::Supports,reference:"assessor:source".into()}];
            let c=[Case{id:"direct".into(),query:t("a","b"),expected:Expected::Supported},
                Case{id:"transfer".into(),query:t("a","c"),expected:Expected::Supported},
                Case{id:"control".into(),query:t("a","d"),expected:Expected::Unknown}];
            let receipt=s.assess_from_trusted_adapter("r1",3,&e,&c).unwrap();
            assert_eq!(receipt,"ImprovedExperimental:1/3/3:transfer=1/2:reviewed=1:regressions=0:model_calls=0");
            assert!(s.assess_from_trusted_adapter("r1",3,&e,&c).is_err());
            println!("ASSESSMENT_RECEIPT {receipt}");
        }
        "verify"=>{
            assert_eq!(s.event_count().unwrap(),3);
            assert!(matches!(s.query(&t("a","c")).unwrap(),Answer::Supported(p) if p.len()==2 && p[0].review_ref=="assessor:source"));
            assert!(OntologyStore::open(path,"other").is_err());
            assert_eq!(s.integrity().unwrap(),"ok");
            println!("ONTOLOGY_PERSISTENCE_PASS events=3 transfer=true replayed_assessment=true model_calls=0 production=false");
        }
        "revoke"=>{
            s.revoke("rev1","r1:hyp:2","review:withdrawn",4).unwrap();
        }
        "qualia-before"=>{
            use triade_core::ontology_qualia::Action;
            let observations=vec![("obs1".into(),t("a","c")),("obs2".into(),t("a","c"))];
            let missions=s.qualia_missions(&observations).unwrap();
            assert_eq!(missions.len(),1);
            assert_eq!(missions[0].action,Action::Research);
            assert_eq!(missions[0].observations,2);
            println!("QUALIA_GAP_PASS missions=1 observations=2 production=false");
        }
        "qualia-after"=>{
            let observations=vec![("obs1".into(),t("a","c")),("obs2".into(),t("a","c"))];
            assert!(s.qualia_missions(&observations).unwrap().is_empty());
            println!("QUALIA_RESOLUTION_PASS missions=0 production=false");
        }
        "verify-revoked"=>{
            assert_eq!(s.event_count().unwrap(),4);
            assert_eq!(s.query(&t("a","c")).unwrap(),Answer::Unknown);
            assert_eq!(s.integrity().unwrap(),"ok");
            println!("ONTOLOGY_REVOCATION_PASS events=4 dependent_answer_unknown=true production=false");
        }
        _=>panic!("unknown operation"),
    }
}
