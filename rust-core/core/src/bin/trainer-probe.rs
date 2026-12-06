use triade_core::{creator::propose_batch,ontology::{Matrix,Triple,Relation,Polarity},packet::{Binding,Organ},
trainer::{assess,Case,Expected,IndependentEvidence,Outcome}};
fn t(a:&str,b:&str)->Triple{Triple{subject:a.into(),relation:Relation::IsA,object:b.into()}}
fn main(){
    let mut m=Matrix::new("lab").unwrap();
    for key in ["a","b","c","d"]{m.concept("lab",key,key).unwrap();}
    m.propose("lab","seed",t("b","c"),Polarity::Supports,"seed:source").unwrap();
    m.review_from_trusted_adapter("lab","seed","seed:review").unwrap();
    let b=propose_batch(&mut m,"lab","r1","creator:source",1,"H\ta\tis-a\tb\tsupports").unwrap();
    let e=[IndependentEvidence{claim_id:b.proposed_ids[0].clone(),triple:t("a","b"),polarity:Polarity::Supports,reference:"assessor:source".into()}];
    let cases=[
        Case{id:"direct".into(),query:t("a","b"),expected:Expected::Supported},
        Case{id:"transfer".into(),query:t("a","c"),expected:Expected::Supported},
        Case{id:"control".into(),query:t("a","d"),expected:Expected::Unknown},
    ];
    let r=assess(&mut m,&Binding{scope:"lab",run_id:"r1",producer:Organ::Creator,receiver:Organ::Trainer,now_ms:2},&b.handoff.unwrap(),&e,&cases).unwrap();
    assert_eq!((r.outcome,r.baseline_correct,r.post_correct,r.transfer_improved,r.reviewed,r.regressions),(Outcome::ImprovedExperimental,1,3,1,1,0));
    println!("TRAINER_ONTOLOGY_PASS baseline=1/3 post=3/3 transfer_improved=1 reviewed=1 regressions=0 model_calls=0 synthetic=true production=false");
}
