use std::fs::File;
use std::path::Path;
use triade_model_store_lab::{Store, NOMIC, QWEN};

fn main() {
    let args: Vec<String> = std::env::args().collect();
    assert!(
        args.len() >= 4,
        "model-probe ROOT MODEL import|acquire [SOURCE]"
    );
    let store = Store::open(Path::new(&args[1])).expect("private lab root");
    let manifest = match args[2].as_str() {
        "qwen" => QWEN,
        "nomic" => NOMIC,
        _ => panic!("unknown pinned model"),
    };
    let result = match args[3].as_str() {
        "import" => {
            assert_eq!(args.len(), 5);
            store.install(manifest, File::open(&args[4]).expect("source"))
        }
        "acquire" => {
            assert_eq!(args.len(), 4);
            store.acquire(manifest)
        }
        _ => panic!("unknown operation"),
    };
    let path = result.expect("verified model");
    println!("MODEL_STORE_PASS {}", path.display());
}
