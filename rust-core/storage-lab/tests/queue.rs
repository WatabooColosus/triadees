use std::path::PathBuf;
use std::process::{Command, Stdio};
use std::sync::atomic::{AtomicU64, Ordering};
use triade_storage_lab::{Error, Store};

static SEQ: AtomicU64 = AtomicU64::new(0);

struct Lab(PathBuf);

impl Lab {
    fn new() -> Self {
        let dir = std::env::temp_dir().join(format!(
            "triade-rust-lab-{}-{}",
            std::process::id(),
            SEQ.fetch_add(1, Ordering::Relaxed)
        ));
        std::fs::create_dir(&dir).unwrap();
        Self(dir)
    }

    fn db(&self) -> PathBuf {
        self.0.join("isolated.sqlite3")
    }
}

impl Drop for Lab {
    fn drop(&mut self) {
        let _ = std::fs::remove_dir_all(&self.0);
    }
}

#[test]
fn persisted_verified_mission_and_isolation() {
    let lab = Lab::new();
    let mut store = Store::open(&lab.db()).unwrap();
    let id = store.enqueue("a", "sum", 20, 22, 2).unwrap();
    assert_eq!(id, store.enqueue("a", "sum", 20, 22, 2).unwrap());
    assert!(matches!(
        store.enqueue("a", "sum", 1, 2, 2),
        Err(Error::Conflict)
    ));
    assert!(store.claim("b", "w", 10, 10).unwrap().is_none());
    assert!(store.status("b", id).unwrap().is_none());
    let token = store.claim("a", "w", 10, 10).unwrap().unwrap();
    store.start(&token, 11).unwrap();
    let result = store.calculate(&token, 12).unwrap();
    assert_eq!(result, 42);
    assert!(matches!(
        store.complete(&token, 12, 43),
        Err(Error::WrongResult)
    ));
    store.complete(&token, 13, result).unwrap();
    drop(store);
    let store = Store::open(&lab.db()).unwrap();
    assert_eq!(store.status("a", id).unwrap(), Some(("completed".into(), Some(42))));
    assert_eq!(store.integrity().unwrap(), "ok");
}

#[test]
fn expired_leases_and_uncertain_effects_survive_reopen() {
    let lab = Lab::new();
    let mut store = Store::open(&lab.db()).unwrap();
    let id = store.enqueue("a", "one", 3, 4, 2).unwrap();
    let first = store.claim("a", "w", 10, 5).unwrap().unwrap();
    drop(store);
    let mut store = Store::open(&lab.db()).unwrap();
    assert_eq!(store.recover_expired("b", 15).unwrap(), 0);
    assert_eq!(store.recover_expired("a", 15).unwrap(), 1);
    let second = store.claim("a", "w", 15, 5).unwrap().unwrap();
    assert_ne!(first, second);
    assert!(matches!(store.start(&first, 16), Err(Error::NotOwner)));
    store.start(&second, 16).unwrap();
    store.renew(&second, 17, 10).unwrap();
    assert_eq!(store.recover_expired("a", 26).unwrap(), 0);
    assert_eq!(store.recover_expired("a", 27).unwrap(), 1);
    assert!(matches!(store.complete(&second, 28, 7), Err(Error::NotOwner)));
    drop(store);
    let mut store = Store::open(&lab.db()).unwrap();
    assert_eq!(store.status("a", id).unwrap(), Some(("completion_uncertain".into(), None)));
    assert!(store.claim("a", "w", 29, 5).unwrap().is_none());
}

#[test]
fn cancellation_exhaustion_and_overflow() {
    let lab = Lab::new();
    let mut store = Store::open(&lab.db()).unwrap();
    assert!(matches!(store.enqueue("a", "overflow", i64::MAX, 1, 1), Err(Error::Overflow)));
    let id = store.enqueue("a", "cancel", 1, 2, 1).unwrap();
    let token = store.claim("a", "w", 10, 5).unwrap().unwrap();
    store.cancel_unstarted(&token, 11).unwrap();
    assert_eq!(store.status("a", id).unwrap(), Some(("cancelled".into(), None)));
    let id = store.enqueue("a", "exhaust", 1, 2, 1).unwrap();
    store.claim("a", "w", 12, 5).unwrap().unwrap();
    assert_eq!(store.recover_expired("a", 17).unwrap(), 1);
    assert_eq!(store.status("a", id).unwrap(), Some(("dead_letter".into(), None)));
}

#[test]
fn competing_processes_cannot_claim_twice() {
    let lab = Lab::new();
    let mut store = Store::open(&lab.db()).unwrap();
    let id = store.enqueue("fixture", "single", 1, 2, 2).unwrap();
    drop(store);
    let mut children = Vec::new();
    for worker in ["first", "second"] {
        children.push(Command::new(env!("CARGO_BIN_EXE_queue-probe"))
            .arg(lab.db())
            .args(["claim", worker])
            .stdout(Stdio::piped())
            .spawn()
            .unwrap());
    }
    let mut outputs: Vec<String> = children.into_iter().map(|child| {
        let out = child.wait_with_output().unwrap();
        assert!(out.status.success());
        String::from_utf8(out.stdout).unwrap().trim().to_owned()
    }).collect();
    outputs.sort();
    assert_eq!(outputs, vec![format!("CLAIMED {id}"), "EMPTY".to_owned()]);
}

#[test]
fn rejects_foreign_database() {
    let lab = Lab::new();
    let conn = rusqlite::Connection::open(lab.db()).unwrap();
    conn.execute("CREATE TABLE accounts(id INTEGER PRIMARY KEY)", []).unwrap();
    drop(conn);
    assert!(matches!(Store::open(&lab.db()), Err(Error::ForeignDatabase)));
    let conn = rusqlite::Connection::open(lab.db()).unwrap();
    let count: i64 = conn.query_row("SELECT count(*) FROM sqlite_schema WHERE name='missions'", [], |r| r.get(0)).unwrap();
    assert_eq!(count, 0);
}

#[test]
fn capability_dispatch_persists_version_and_verifies_correct_operation() {
    let lab = Lab::new();
    let mut store = Store::open(&lab.db()).unwrap();
    assert!(matches!(
        store.enqueue_capability("a", "unknown", "shell", 1, 2, 2),
        Err(Error::InvalidInput)
    ));
    let id = store.enqueue_capability("a", "cmp", "arithmetic.compare.v1", 20, 22, 2).unwrap();
    assert!(matches!(store.enqueue("a", "cmp", 20, 22, 2), Err(Error::Conflict)));
    drop(store);
    let mut store = Store::open(&lab.db()).unwrap();
    let token = store.claim("a", "w", 10, 20).unwrap().unwrap();
    assert_eq!(token.id(), id);
    store.start(&token, 11).unwrap();
    assert_eq!(store.calculate(&token, 12).unwrap(), -1);
    assert!(matches!(store.complete(&token, 12, 42), Err(Error::WrongResult)));
    store.complete(&token, 13, -1).unwrap();
    drop(store);
    let conn = rusqlite::Connection::open(lab.db()).unwrap();
    let row: (String, String, i64) = conn.query_row(
        "SELECT capability,verifier,result FROM missions WHERE id=?1",
        [id],
        |r| Ok((r.get(0)?, r.get(1)?, r.get(2)?)),
    ).unwrap();
    assert_eq!(row, ("arithmetic.compare.v1".into(), "compare_i128_v1".into(), -1));
}

#[test]
fn old_lab_schema_is_not_silently_migrated() {
    let lab = Lab::new();
    let conn = rusqlite::Connection::open(lab.db()).unwrap();
    conn.pragma_update(None, "application_id", 0x54524c42_i32).unwrap();
    conn.pragma_update(None, "user_version", 1).unwrap();
    drop(conn);
    assert!(matches!(Store::open(&lab.db()), Err(Error::ForeignDatabase)));
}
