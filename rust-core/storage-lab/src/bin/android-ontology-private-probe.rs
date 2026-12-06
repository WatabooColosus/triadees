use std::path::Path;
use triade_storage_lab::android_ontology_lab::{advance,verify,revoke};
fn main(){
    let a:Vec<String>=std::env::args().collect();
    assert_eq!(a.len(),4);
    let p=Path::new(&a[1]);
    let result=match a[2].as_str(){
        "advance"=>advance(p,true),"verify"=>verify(p,true),"revoke"=>revoke(p,true),
        "denied"=>advance(p,false),_=>panic!("unknown phase")
    };
    if a[2]=="denied"{assert!(result.is_err());assert!(!p.exists());}
    else{assert_eq!(result.unwrap(),a[3].parse::<i32>().unwrap());}
    println!("ONTOLOGY_PRIVATE_CONTRACT_PASS phase={} expected={}",a[2],a[3]);
}
