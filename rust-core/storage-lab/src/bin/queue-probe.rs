use std::path::Path;
use triade_storage_lab::Store;

fn main() {
    let args: Vec<String> = std::env::args().collect();
    assert!(args.len() >= 3, "queue-probe DB COMMAND [ARG]");
    let mut store = Store::open(Path::new(&args[1])).expect("lab database");
    match args[2].as_str() {
        "claim" => {
            assert_eq!(args.len(), 4);
            match store.claim("fixture", &args[3], 10, 30).expect("claim") {
                Some(token) => println!("CLAIMED {}", token.id()),
                None => println!("EMPTY"),
            }
        }
        "seed" => {
            assert_eq!(args.len(), 3);
            let id = store.enqueue("fixture", "native-sum", 20, 22, 2).unwrap();
            println!("SEEDED {id}");
            let second = store.enqueue_capability("fixture", "native-compare", "arithmetic.compare.v1", 20, 22, 2).unwrap();
            println!("SEEDED_COMPARE {second}");
        }
        "execute" => {
            assert_eq!(args.len(), 3);
            let token = store.claim("fixture", "native-worker", 10, 30).unwrap().unwrap();
            store.start(&token, 11).unwrap();
            let value = store.calculate(&token, 12).unwrap();
            assert!(matches!(store.complete(&token, 12, value + 1), Err(triade_storage_lab::Error::WrongResult)));
            store.complete(&token, 13, value).unwrap();
            println!("NATIVE_MISSION_COMPLETED id={} result={value}", token.id());
        }
        "verify" => {
            assert_eq!(args.len(), 4);
            let id = args[3].parse::<i64>().unwrap();
            assert_eq!(store.status("fixture", id).unwrap(), Some(("completed".into(), Some(42))));
            assert_eq!(store.status("fixture", id + 1).unwrap(), Some(("completed".into(), Some(-1))));
            assert!(store.status("another-owner", id).unwrap().is_none());
            assert!(store.claim("fixture", "other-worker", 50, 30).unwrap().is_none());
            assert_eq!(store.integrity().unwrap(), "ok");
            println!("NATIVE_CAPABILITIES_RECOVERY_PASS sum=42 compare=-1 integrity=ok");
        }
        _ => panic!("unknown laboratory command"),
    }
}
