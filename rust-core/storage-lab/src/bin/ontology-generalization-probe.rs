//! Deterministic held-out structural transfer across three independent fixtures.
//! No real-world truth, general language understanding or trained weights implied.
use std::{path::Path,time::Instant};
use triade_core::{ontology::{Triple,Relation,Polarity,Answer},
    trainer::{Case,Expected,IndependentEvidence},hybrid::ResultKind};
use triade_storage_lab::{ontology_store::OntologyStore,life::{observe,cpu_ticks}};

struct Domain{scope:&'static str,a:&'static str,b:&'static str,c:&'static str,d:&'static str,e:&'static str}
const DOMAINS:[Domain;3]=[
    Domain{scope:"biology",a:"perro",b:"mamifero",c:"vertebrado",d:"animal",e:"mineral"},
    Domain{scope:"mechanics",a:"taladro",b:"herramienta",c:"artefacto",d:"objeto",e:"alimento"},
    Domain{scope:"music",a:"guitarra",b:"cordofono",c:"instrumento",d:"objeto",e:"planeta"},
];
fn t(a:&str,b:&str)->Triple{Triple{subject:a.into(),relation:Relation::IsA,object:b.into()}}
fn lesson(d:&Domain)->[Case;3]{
    [Case{id:"direct".into(),query:t(d.a,d.b),expected:Expected::Supported},
     Case{id:"transfer".into(),query:t(d.a,d.c),expected:Expected::Supported},
     Case{id:"control".into(),query:t(d.a,d.e),expected:Expected::Unknown}]
}
fn heldout(d:&Domain)->[(String,Expected);4]{
    [(format!("¿{} es un subtipo de {}?",d.a,d.d),Expected::Supported),
     (format!("¿{} es una clase de {}?",d.b,d.d),Expected::Supported),
     (format!("¿{} se relaciona con {}?",d.a,d.d),Expected::Unknown),
     (format!("¿{} es un tipo de {}?",d.d,d.a),Expected::Unknown)]
}
fn measure(s:&OntologyStore,d:&Domain)->(usize,usize,usize){
    let cases=heldout(d);
    let inputs:Vec<_>=cases.iter().map(|(q,_)|q.clone()).collect();
    let mut correct=0;let mut supported=0;let mut calls=0;
    let before=observe().unwrap();
    let ticks=cpu_ticks().unwrap();
    let started=Instant::now();
    let results=s.symbolic_batch(&inputs,true).unwrap();
    let elapsed=started.elapsed().as_micros();
    let after_ticks=cpu_ticks().unwrap();
    let after=observe().unwrap();
    assert_eq!(results.len(),cases.len());
    for (r,(_,expected)) in results.iter().zip(&cases){
        calls+=usize::from(r.model_calls);
        let ResultKind::Symbolic{answer,..}=&r.kind else{panic!("non-symbolic result: {:?}",r.kind);};
        supported+=usize::from(matches!(answer,Answer::Supported(_)));
        correct+=usize::from(matches!((answer,expected),(Answer::Supported(_),Expected::Supported)|(Answer::Unknown,Expected::Unknown)));
    }
    println!("GENERALIZATION_METRICS domain={} elapsed_us={} cpu_ticks={} rss_before_kib={} rss_after_kib={} available_after_kib={} calls={}",
        d.scope,elapsed,after_ticks.checked_sub(ticks).unwrap(),before.rss_kib,after.rss_kib,after.available_kib,calls);
    (correct,supported,calls)
}
fn main(){
    let args:Vec<String>=std::env::args().collect();assert_eq!(args.len(),3);
    let directory=Path::new(&args[1]);
    assert!(directory.is_dir());
    let phase=args[2].as_str();
    let mut correct=0;let mut supported=0;let mut calls=0;
    for d in &DOMAINS{
        let db=directory.join(format!("{}.sqlite3",d.scope));
        let mut s=OntologyStore::open(&db,d.scope).unwrap();
        match phase{
            "baseline"=>{
                assert_eq!(s.event_count().unwrap(),0);
                s.seed_from_trusted_adapter("seed1",&t(d.b,d.c),Polarity::Supports,"seed:source1","seed:review1",1).unwrap();
                s.seed_from_trusted_adapter("seed2",&t(d.c,d.d),Polarity::Supports,"seed:source2","seed:review2",2).unwrap();
                let raw=format!("C\t{}\t{}\nC\t{}\t{}\nH\t{}\tis-a\t{}\tsupports",d.a,d.a,d.e,d.e,d.a,d.b);
                s.propose("r1","creator:source",3,&raw).unwrap();
            }
            "teach"=>{
                assert_eq!(s.event_count().unwrap(),3);
                let e=[IndependentEvidence{claim_id:"r1:hyp:2".into(),triple:t(d.a,d.b),polarity:Polarity::Supports,reference:"assessor:source".into()}];
                let receipt=s.assess_from_trusted_adapter("r1",4,&e,&lesson(d)).unwrap();
                assert_eq!(receipt,"ImprovedExperimental:1/3/3:transfer=1/2:reviewed=1:regressions=0:model_calls=0");
                continue;
            }
            "retention"=>assert_eq!(s.event_count().unwrap(),4),
            "revoke"=>{
                assert_eq!(s.event_count().unwrap(),4);
                s.revoke("rev1","r1:hyp:2","review:withdrawn",5).unwrap();
                continue;
            }
            "revoked"=>assert_eq!(s.event_count().unwrap(),5),
            _=>panic!("unknown phase"),
        }
        assert_eq!(s.integrity().unwrap(),"ok");
        let (c,p,m)=measure(&s,d);correct+=c;supported+=p;calls+=m;
        assert_eq!(m,0);
        assert_eq!(c,if phase=="retention"{4}else{3});
        assert_eq!(p,if phase=="retention"{2}else{1});
    }
    if phase=="teach"||phase=="revoke"{return;}
    println!("GENERALIZATION_PASS phase={phase} domains=3 correct={correct}/12 supported={supported} model_calls={calls} synthetic=true production=false");
}
