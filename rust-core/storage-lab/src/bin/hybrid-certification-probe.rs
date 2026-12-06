use std::path::Path;
fn main(){let a:Vec<_>=std::env::args().collect();assert_eq!(a.len(),3);triade_storage_lab::ontology_store::hybrid_certification::run(Path::new(&a[1]),&a[2]);}
