use triade_core::ontology::{Answer, Matrix, Polarity, Relation, Triple};

fn main() {
    let mut m = Matrix::new("synthetic-lab").unwrap();
    for id in ["sample", "class-a", "class-b", "class-c"] {
        m.concept("synthetic-lab", id, id).unwrap();
    }
    let t = |a: &str, relation, b: &str| Triple { subject:a.into(),relation,object:b.into() };
    let wanted=t("sample",Relation::InstanceOf,"class-c");
    for (id, triple) in [
        ("a",t("sample",Relation::InstanceOf,"class-a")),
        ("b",t("class-a",Relation::IsA,"class-b")),
        ("c",t("class-b",Relation::IsA,"class-c")),
    ] {
        m.propose("synthetic-lab",id,triple,Polarity::Supports,&format!("fixture:{id}")).unwrap();
    }
    assert_eq!(m.query("synthetic-lab",&wanted),Ok(Answer::Unknown));
    for id in ["a","b","c"] {
        m.review_from_trusted_adapter("synthetic-lab",id,&format!("review:{id}")).unwrap();
    }
    let Answer::Supported(proof)=m.query("synthetic-lab",&wanted).unwrap() else { panic!("missing proof") };
    assert_eq!(proof.len(),3);
    m.revoke("synthetic-lab","b").unwrap();
    assert_eq!(m.query("synthetic-lab",&wanted),Ok(Answer::Unknown));
    println!("ONTOLOGY_CORE_PASS proof_steps=3 revoked_unknown=true model_calls=0 synthetic=true production=false");
}
