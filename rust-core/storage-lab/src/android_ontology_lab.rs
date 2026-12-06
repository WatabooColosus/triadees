//! Bounded, isolated ontology curriculum for the Android convergence laboratory.
//! No access to conversations, no model calls, no external evidence or stable promotion.
use crate::{Error, Result, ontology_store::OntologyStore};
use std::path::Path;
use triade_core::{ontology::{Triple, Relation, Polarity, Answer},
    trainer::{Case, Expected, IndependentEvidence}, ontology_qualia::Action};
const SCOPE: &str = "v129-android-ontology-fixture";
fn t(a:&str,b:&str)->Triple{Triple{subject:a.into(),relation:Relation::IsA,object:b.into()}}
/// The trusted caller supplies a private, dedicated file path, never a profile DB.
/// A full lesson is resumable from its committed prefix; no clearing or replacement.
/// Returned phase codes describe durable experimental state, not authorization.
pub fn advance(path:&Path, authorized:bool)->Result<i32>{
    if !authorized{return Err(Error::NotOwner);}
    let mut s=OntologyStore::open(path,SCOPE)?;
    let n=s.event_count()?;
    if n==0 {
        s.seed_from_trusted_adapter("seed",&t("b","c"),Polarity::Supports,"fixture:seed","fixture:review",1)?;
    }
    if s.event_count()?==1 {
        s.propose("lesson","fixture:creator",2,"C\ta\ta\nC\td\td\nH\ta\tis-a\tb\tsupports")?;
    }
    if s.event_count()?==2 {
        if s.query(&t("a","c"))?!=Answer::Unknown{return Err(Error::Conflict);}
        let missions=s.qualia_missions(&[("obs1".into(),t("a","c")),("obs2".into(),t("a","c"))])?;
        if missions.len()!=1||missions[0].action!=Action::Research{return Err(Error::Conflict);}
        let e=[IndependentEvidence{claim_id:"lesson:hyp:2".into(),triple:t("a","b"),polarity:Polarity::Supports,reference:"fixture:assessor".into()}];
        let c=[Case{id:"direct".into(),query:t("a","b"),expected:Expected::Supported},
            Case{id:"transfer".into(),query:t("a","c"),expected:Expected::Supported},
            Case{id:"control".into(),query:t("a","d"),expected:Expected::Unknown}];
        let receipt=s.assess_from_trusted_adapter("lesson",3,&e,&c)?;
        if receipt!="ImprovedExperimental:1/3/3:transfer=1/2:reviewed=1:regressions=0:model_calls=0"{return Err(Error::Conflict);}
    }
    verify(path,authorized)
}
pub fn verify(path:&Path,authorized:bool)->Result<i32>{
    if !authorized{return Err(Error::NotOwner);}
    if !path.is_file(){return Ok(0);}
    let s=OntologyStore::open(path,SCOPE)?;
    if s.integrity()? !="ok"{return Err(Error::Conflict);}
    match s.event_count()?{
        0..=2=>Ok(1),
        3 if matches!(s.query(&t("a","c"))?,Answer::Supported(p) if p.len()==2&&p[0].review_ref=="fixture:assessor")
            && s.query(&t("a","d"))?==Answer::Unknown
            && s.qualia_missions(&[("obs1".into(),t("a","c")),("obs2".into(),t("a","c"))])?.is_empty()=>Ok(3),
        4 if s.query(&t("a","c"))?==Answer::Unknown=>Ok(4),
        _=>Err(Error::Conflict),
    }
}
pub fn revoke(path:&Path,authorized:bool)->Result<i32>{
    if !authorized{return Err(Error::NotOwner);}
    match verify(path,true)? {
        4=>return Ok(4),
        3=>{},
        _=>return Err(Error::Conflict),
    }
    let mut s=OntologyStore::open(path,SCOPE)?;
    s.revoke("withdraw","lesson:hyp:2","fixture:withdrawal",4)?;
    verify(path,true)
}
