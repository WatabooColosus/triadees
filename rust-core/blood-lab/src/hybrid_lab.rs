//! Actual pinned Blood call, using explicit laboratory resource fixtures.
use triade_core::{adaptive::{Planner,Power,Residency,Sample},hybrid::{answer,Admission,ResultKind},
model_router::Inventory,ontology::{Matrix,Triple,Relation,Polarity,Answer}};
pub fn run(path:&str){
    let mut m=Matrix::new("hybrid-lab").unwrap();
    for (id,label) in [("dog","Perro"),("animal","Animal")]{m.concept("hybrid-lab",id,label).unwrap();}
    m.propose("hybrid-lab","edge",Triple{subject:"dog".into(),relation:Relation::IsA,object:"animal".into()},Polarity::Supports,"fixture:source").unwrap();
    m.review_from_trusted_adapter("hybrid-lab","edge","fixture:review").unwrap();
    let admission=Admission{now_ms:1,sample:Some(Sample{sampled_at_ms:1,available_mib:4096,thermal:0,battery_percent:100,power:Power::External,low_memory:false}),inventory:Inventory{qwen_verified:true,generation_backend_ready:true,..Default::default()},residency:Residency::Empty,authorized:true,cpu_verified:true};
    let mut planner=Planner::default();
    let known=answer(&m,"hybrid-lab","¿Perro es un tipo de animal?",&mut planner,&admission,|_,_,_|panic!("symbolic path called model")).unwrap();
    assert_eq!(known.model_calls,0);
    assert!(matches!(known.kind,ResultKind::Symbolic{answer:Answer::Supported(_),..}));
    let actual=answer(&m,"hybrid-lab","¿Perro es un animal?",&mut planner,&admission,|system,prompt,limit|{
        let (text,stats)=super::generate(path,system,prompt,limit as i32).expect("actual native inference");
        println!("HYBRID_MODEL_OBSERVED tokens={} output={:?}",stats[1],text);
        Ok(text)
    }).unwrap();
    assert_eq!(actual.model_calls,1);
    let outcome=match actual.kind{
        ResultKind::NeedsConfirmation{..}=>"proposal",
        ResultKind::Deferred=>"abstained",
        ResultKind::ModelFailed=>"rejected",
        other=>panic!("unexpected outcome {other:?}"),
    };
    println!("HYBRID_BLOOD_PASS symbolic_calls=0 ambiguous_calls=1 outcome={outcome} auto_confirmed=false telemetry=fixture production=false");
}
