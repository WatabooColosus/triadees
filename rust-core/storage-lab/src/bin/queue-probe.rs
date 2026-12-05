use std::path::Path;
use triade_storage_lab::Store;

fn main() {
    let args: Vec<String> = std::env::args().collect();
    assert_eq!(args.len(), 4, "queue-probe DB claim WORKER");
    assert_eq!(args[2], "claim");
    let mut store = Store::open(Path::new(&args[1])).expect("lab database");
    match store.claim("fixture", &args[3], 10, 30).expect("claim") {
        Some(token) => println!("CLAIMED {}", token.id()),
        None => println!("EMPTY"),
    }
}
