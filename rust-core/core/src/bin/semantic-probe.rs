use triade_core::{ontology::{Matrix,Triple,Relation,Polarity,Answer},semantic::{interpret,Interpretation}};
fn main(){
    let mut m=Matrix::new("lab").unwrap();
    for (id,label) in [("one","Motor eléctrico"),("two","Máquina"),("three","Dispositivo")]{
        m.concept("lab",id,label).unwrap();
    }
    for (id,a,b) in [("1","one","two"),("2","two","three")]{
        m.propose("lab",id,Triple{subject:a.into(),relation:Relation::IsA,object:b.into()},Polarity::Supports,&format!("source:{id}")).unwrap();
        m.review_from_trusted_adapter("lab",id,&format!("review:{id}")).unwrap();
    }
    let mut resolved=0;
    for q in ["¿Motor eléctrico es un tipo de dispositivo?","¿El motor electrico es una subclase de dispositivo?"]{
        assert!(matches!(interpret(&m,"lab",q).unwrap(),Interpretation::Resolved{answer:Answer::Supported(p),..} if p.len()==2));
        resolved+=1;
    }
    assert!(matches!(interpret(&m,"lab","¿Motor eléctrico es un dispositivo?").unwrap(),Interpretation::Ambiguous{..}));
    assert!(matches!(interpret(&m,"lab","¿Qué puedo hacer con un motor eléctrico?").unwrap(),Interpretation::NeedsInterpretation{..}));
    println!("SEMANTIC_ONTOLOGY_PASS resolved={resolved} ambiguous=1 fallback=1 model_calls=0 synthetic=true production=false");
}
