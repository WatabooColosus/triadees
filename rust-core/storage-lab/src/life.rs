//! Isolated observe-only heartbeat ledger, Linux/Android procfs adapter.
//! No restart, external effects, device thermal reading or productive Runner.
use crate::{Error, Result};
use rusqlite::{params, Connection, OptionalExtension, TransactionBehavior};
use std::fs;
use std::path::{Path, PathBuf};
use std::time::Duration;

const APP_ID: i32 = 0x54524c46;
const SCHEMA: &str = "
CREATE TABLE heartbeat (
    id INTEGER PRIMARY KEY CHECK(id=1),
    pid INTEGER NOT NULL CHECK(pid>0),
    start_ticks INTEGER NOT NULL CHECK(start_ticks>0),
    cycle INTEGER NOT NULL CHECK(cycle>0),
    uptime_ms INTEGER NOT NULL CHECK(uptime_ms>=0),
    rss_kib INTEGER NOT NULL CHECK(rss_kib>0),
    available_kib INTEGER NOT NULL CHECK(available_kib>0),
    state TEXT NOT NULL CHECK(state IN ('running','stopped','interrupted'))
);
CREATE TABLE interruptions (
    cycle INTEGER PRIMARY KEY,
    pid INTEGER NOT NULL,
    start_ticks INTEGER NOT NULL,
    last_uptime_ms INTEGER NOT NULL,
    reconciled_uptime_ms INTEGER NOT NULL
);";

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Reading {
    pub pid: u32,
    pub start_ticks: i64,
    pub uptime_ms: i64,
    pub rss_kib: i64,
    pub available_kib: i64,
}

// Scoped trusted platform adapter. Only the JNI thread invoking the
// operation can supply it; no global fake readings or persistent override.
type Observer=Box<dyn Fn()->Result<(i64,i64)>>;
thread_local!{static PLATFORM:std::cell::RefCell<Option<Observer>>=std::cell::RefCell::new(None);}
pub fn with_platform_observer<T>(observer:impl Fn()->Result<(i64,i64)>+'static,work:impl FnOnce()->T)->T{
    struct Reset(Option<Observer>);
    impl Drop for Reset{fn drop(&mut self){PLATFORM.with(|p|{p.replace(self.0.take());});}}
    let old=PLATFORM.with(|p|p.replace(Some(Box::new(observer))));
    let _reset=Reset(old);
    work()
}
pub(crate) fn platform_observer_active()->bool{PLATFORM.with(|p|p.borrow().is_some())}
fn platform()->Option<Result<(i64,i64)>>{
    PLATFORM.with(|p|p.borrow().as_ref().map(|read|read().and_then(|(now,available)|{
        if now<0||available<=0{Err(Error::InvalidInput)}else{Ok((now,available))}
    })))
}
fn uptime() -> Result<i64> {
    if let Some(r)=platform(){return r.map(|v|v.0);}
    proc_uptime()
}
fn proc_uptime() -> Result<i64> {
    let raw = fs::read_to_string("/proc/uptime").map_err(|_| Error::InvalidInput)?;
    let v: f64 = raw.split_whitespace().next().ok_or(Error::InvalidInput)?
        .parse().map_err(|_| Error::InvalidInput)?;
    if !v.is_finite() || !(0.0..1e12).contains(&v) { return Err(Error::InvalidInput); }
    Ok((v * 1000.0) as i64)
}

fn proc_identity(pid: u32) -> Result<(i64, bool)> {
    let raw = fs::read_to_string(format!("/proc/{pid}/stat")).map_err(|_| Error::InvalidInput)?;
    let (_, tail) = raw.rsplit_once(')').ok_or(Error::InvalidInput)?;
    let fields: Vec<_> = tail.split_whitespace().collect();
    // Field 3 (state) is index 0, field 22 (starttime) is index 19.
    let ticks: i64 = fields.get(19).ok_or(Error::InvalidInput)?.parse().map_err(|_| Error::InvalidInput)?;
    if ticks <= 0 { return Err(Error::InvalidInput); }
    let alive = matches!(fields.first().copied(), Some("R" | "S" | "D" | "I"));
    Ok((ticks, alive))
}

fn kib(raw: &str, label: &str) -> Result<i64> {
    let line = raw.lines().find(|line| line.starts_with(label)).ok_or(Error::InvalidInput)?;
    let mut fields = line[label.len()..].split_whitespace();
    let value: i64 = fields.next().ok_or(Error::InvalidInput)?.parse().map_err(|_| Error::InvalidInput)?;
    if value <= 0 || fields.next() != Some("kB") { return Err(Error::InvalidInput); }
    Ok(value)
}

/// Raw kernel CPU accounting in clock ticks; no guessed clock frequency.
pub fn cpu_ticks() -> Result<u64> {
    let raw = fs::read_to_string("/proc/self/stat").map_err(|_| Error::InvalidInput)?;
    let (_, tail) = raw.rsplit_once(')').ok_or(Error::InvalidInput)?;
    let fields: Vec<_> = tail.split_whitespace().collect();
    let user: u64 = fields.get(11).ok_or(Error::InvalidInput)?.parse().map_err(|_| Error::InvalidInput)?;
    let system: u64 = fields.get(12).ok_or(Error::InvalidInput)?.parse().map_err(|_| Error::InvalidInput)?;
    user.checked_add(system).ok_or(Error::Overflow)
}

pub fn observe() -> Result<Reading> {
    let pid = std::process::id();
    let (start_ticks, alive) = proc_identity(pid)?;
    if !alive { return Err(Error::InvalidInput); }
    let status = fs::read_to_string("/proc/self/status").map_err(|_| Error::InvalidInput)?;
    let (uptime_ms,available_kib)=match platform(){
        Some(r)=>r?,
        None=>{
            let memory=fs::read_to_string("/proc/meminfo").map_err(|_|Error::InvalidInput)?;
            (proc_uptime()?,kib(&memory,"MemAvailable:")?)
        }
    };
    Ok(Reading {pid,start_ticks,uptime_ms,rss_kib:kib(&status,"VmRSS:")?,available_kib})
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Health { Missing, Stopped, Interrupted, Stale, Unverified, ResourceLimited, Fresh }

pub struct Ledger {
    conn: Connection,
    lock_path: PathBuf,
    // SQLite transaction is released by the OS on process death.
    // Every writer in schema v2 must hold this separate database lock.
    writer: Option<Connection>,
}

impl Ledger {
    pub fn open(path: &Path) -> Result<Self> {
        let mut conn = Connection::open(path)?;
        conn.busy_timeout(Duration::from_secs(5))?;
        let tx = conn.transaction_with_behavior(TransactionBehavior::Immediate)?;
        let id: i32 = tx.query_row("PRAGMA application_id", [], |r| r.get(0))?;
        let version: i32 = tx.query_row("PRAGMA user_version", [], |r| r.get(0))?;
        let count: i64 = tx.query_row("SELECT count(*) FROM sqlite_schema WHERE name NOT LIKE 'sqlite_%'", [], |r| r.get(0))?;
        if id == 0 && version == 0 && count == 0 {
            tx.pragma_update(None,"application_id",APP_ID)?;
            tx.pragma_update(None,"user_version",2)?;
            tx.execute_batch(SCHEMA)?;
        } else if id != APP_ID || version != 2 { return Err(Error::ForeignDatabase); }
        tx.commit()?;
        conn.pragma_update(None,"journal_mode","WAL")?;
        conn.pragma_update(None,"synchronous","FULL")?;
        let mut lock_name = path.as_os_str().to_os_string();
        lock_name.push(".writer-lock.sqlite3");
        Ok(Self { conn, lock_path: PathBuf::from(lock_name), writer: None })
    }

    fn acquire_writer(&mut self) -> Result<()> {
        if self.writer.is_none() {
            let lock = Connection::open(&self.lock_path)?;
            lock.busy_timeout(Duration::ZERO)?;
            // A write reservation, not a marker file. No lock deletion.
            lock.execute_batch("BEGIN IMMEDIATE")?;
            self.writer = Some(lock);
        }
        Ok(())
    }

    /// Reconcile an abandoned heartbeat only after taking the exclusive
    /// cooperating-writer lock. Never infer death solely from /proc denial.
    pub fn reconcile_interrupted(&mut self) -> Result<bool> {
        if self.writer.is_some() {
            return Err(Error::Conflict);
        }
        self.acquire_writer()?;
        let now = uptime()?;
        let tx = self.conn.transaction_with_behavior(TransactionBehavior::Immediate)?;
        let changed = tx.execute(
            "INSERT INTO interruptions(cycle,pid,start_ticks,last_uptime_ms,reconciled_uptime_ms)
             SELECT cycle,pid,start_ticks,uptime_ms,?1 FROM heartbeat WHERE id=1 AND state='running'",
            [now],
        )?;
        let updated = tx.execute("UPDATE heartbeat SET state='interrupted' WHERE id=1 AND state='running'", [])?;
        if changed != updated { return Err(Error::Conflict); }
        tx.commit()?;
        self.writer.take();
        Ok(changed == 1)
    }

    pub fn interruption_count(&self) -> Result<i64> {
        Ok(self.conn.query_row("SELECT count(*) FROM interruptions", [], |r| r.get(0))?)
    }

    /// An abandoned running heartbeat requires explicit reconciliation.
    pub fn tick(&mut self) -> Result<i64> {
        let already_owner = self.writer.is_some();
        self.acquire_writer()?;
        let r = observe()?;
        let tx = self.conn.transaction_with_behavior(TransactionBehavior::Immediate)?;
        let old: Option<(u32,i64,i64,i64,String)> = tx.query_row(
            "SELECT pid,start_ticks,cycle,uptime_ms,state FROM heartbeat WHERE id=1",[],
            |r| Ok((r.get(0)?,r.get(1)?,r.get(2)?,r.get(3)?,r.get(4)?))
        ).optional()?;
        let cycle = match old {
            None => 1,
            Some((pid,ticks,cycle,last,state)) => {
                if state=="running" && (!already_owner || pid!=r.pid || ticks!=r.start_ticks || last>r.uptime_ms) {
                    self.writer.take();
                    return Err(Error::Conflict);
                }
                cycle.checked_add(1).ok_or(Error::Overflow)?
            }
        };
        tx.execute("INSERT INTO heartbeat VALUES(1,?1,?2,?3,?4,?5,?6,'running')
            ON CONFLICT(id) DO UPDATE SET pid=excluded.pid,start_ticks=excluded.start_ticks,
            cycle=excluded.cycle,uptime_ms=excluded.uptime_ms,rss_kib=excluded.rss_kib,
            available_kib=excluded.available_kib,state='running'",
            params![r.pid,r.start_ticks,cycle,r.uptime_ms,r.rss_kib,r.available_kib])?;
        tx.commit()?;
        Ok(cycle)
    }

    pub fn stop(&mut self) -> Result<()> {
        if self.writer.is_none() { return Err(Error::NotOwner); }
        // Clean shutdown needs actual process identity, not available RAM.
        let pid=std::process::id();
        let (start_ticks,alive)=proc_identity(pid)?;
        if !alive{return Err(Error::NotOwner);}
        if self.conn.execute("UPDATE heartbeat SET state='stopped'
            WHERE id=1 AND pid=?1 AND start_ticks=?2 AND state='running'",
            params![pid,start_ticks])? != 1 { return Err(Error::NotOwner); }
        self.writer.take();
        Ok(())
    }

    pub fn inspect(&self) -> Result<(Health,i64)> {
        let row: Option<(u32,i64,i64,i64,i64,String)> = self.conn.query_row(
            "SELECT pid,start_ticks,cycle,uptime_ms,available_kib,state FROM heartbeat WHERE id=1",[],
            |r| Ok((r.get(0)?,r.get(1)?,r.get(2)?,r.get(3)?,r.get(4)?,r.get(5)?))
        ).optional()?;
        let Some((pid,start,cycle,last,available,state))=row else {return Ok((Health::Missing,0));};
        if state=="stopped" {return Ok((Health::Stopped,cycle));}
        if state=="interrupted" {return Ok((Health::Interrupted,cycle));}
        let now=uptime()?;
        let health=if now<last || now-last>12000 {Health::Stale}
            else if proc_identity(pid).ok()!=Some((start,true)) {Health::Unverified}
            else if available<512*1024 {Health::ResourceLimited}
            else {Health::Fresh};
        Ok((health,cycle))
    }

    pub fn integrity(&self) -> Result<String> {
        Ok(self.conn.query_row("PRAGMA integrity_check",[],|r|r.get(0))?)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn proc_kib_rejects_missing_and_wrong_units() {
        assert_eq!(kib("VmRSS: 1024 kB\n","VmRSS:").unwrap(),1024);
        assert!(kib("VmRSS: 0 kB","VmRSS:").is_err());
        assert!(kib("VmRSS: 42 MB","VmRSS:").is_err());
        assert!(kib("Other: 42 kB","VmRSS:").is_err());
    }
    #[test]
    fn trusted_platform_adapter_is_scoped_and_fails_closed(){
        with_platform_observer(||Ok((12345,4096)),||{
            let r=observe().unwrap();assert_eq!(r.uptime_ms,12345);assert_eq!(r.available_kib,4096);
            assert!(with_platform_observer(||Err(Error::InvalidInput),observe).is_err());
            assert_eq!(observe().unwrap().uptime_ms,12345);
        });
        assert!(platform().is_none());
    }
    #[test]
    fn refuse_foreign_database() {
        let path=std::env::temp_dir().join(format!("triade-life-foreign-{}.sqlite3",std::process::id()));
        assert!(!path.exists());
        let conn=Connection::open(&path).unwrap();
        conn.execute("CREATE TABLE foreign_data(x INTEGER)",[]).unwrap();
        drop(conn);
        assert!(matches!(Ledger::open(&path),Err(Error::ForeignDatabase)));
        fs::remove_file(path).unwrap();
    }
}
