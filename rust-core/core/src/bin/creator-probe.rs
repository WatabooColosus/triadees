use triade_core::{creator::{need,propose_batch,Need},ontology::{Matrix,Triple,Relation}};
fn main(){
    let mut m=Matrix::new("lab").unwrap();
    let raw="C\tpart\tPart\nC\tclass\tClass\nH\tpart\tinstance-of\tclass\tsupports";
    let wanted=Triple{subject:"part".into(),relation:Relation::InstanceOf,object:"class".into()};
    assert_eq!(need(&m,"lab",&wanted).unwrap(),Need::MissingConcept);
    let b=propose_batch(&mut m,"lab","run1","fixture:source",1,raw).unwrap();
    assert_eq!(b.proposed_ids.len(),1);
    assert!(b.handoff.is_some());
    assert_eq!(need(&m,"lab",&wanted).unwrap(),Need::Research);
    let second=propose_batch(&mut m,"lab","run2","fixture:source",2,raw).unwrap();
    assert_eq!(second.duplicates,1);
    assert!(second.handoff.is_none());
    println!("CREATOR_ONTOLOGY_PASS proposed=1 duplicate=1 promoted=0 handoff=true model_calls=0 synthetic=true production=false");
}
