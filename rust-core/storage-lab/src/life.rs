//! Isolated observe-only heartbeat ledger, Linux/Android procfs adapter.
//! No restart, external effects, device thermal reading or productive Runner.
use crate::{Error, Result};
use rusqlite::{params, Connection, OptionalExtension, TransactionBehavior};
use std::fs;
use std::path::Path;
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
    state TEXT NOT NULL CHECK(state IN ('running','stopped'))
);";

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Reading {
    pub pid: u32,
    pub start_ticks: i64,
    pub uptime_ms: i64,
    pub rss_kib: i64,
    pub available_kib: i64,
}

fn uptime() -> Result<i64> {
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
    let memory = fs::read_to_string("/proc/meminfo").map_err(|_| Error::InvalidInput)?;
    Ok(Reading {
        pid, start_ticks, uptime_ms: uptime()?,
        rss_kib: kib(&status,"VmRSS:")?,
        available_kib: kib(&memory,"MemAvailable:")?,
    })
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Health { Missing, Stopped, Stale, Unverified, ResourceLimited, Fresh }

pub struct Ledger { conn: Connection }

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
            tx.pragma_update(None,"user_version",1)?;
            tx.execute_batch(SCHEMA)?;
        } else if id != APP_ID || version != 1 { return Err(Error::ForeignDatabase); }
        tx.commit()?;
        conn.pragma_update(None,"journal_mode","WAL")?;
        conn.pragma_update(None,"synchronous","FULL")?;
        Ok(Self{conn})
    }

    /// Do not replace a running owner, even after a crash: reconciliation is
    /// an explicit future operation. A stopped owner can be replaced.
    pub fn tick(&mut self) -> Result<i64> {
        let r = observe()?;
        let tx = self.conn.transaction_with_behavior(TransactionBehavior::Immediate)?;
        let old: Option<(u32,i64,i64,i64,String)> = tx.query_row(
            "SELECT pid,start_ticks,cycle,uptime_ms,state FROM heartbeat WHERE id=1",[],
            |r| Ok((r.get(0)?,r.get(1)?,r.get(2)?,r.get(3)?,r.get(4)?))
        ).optional()?;
        let cycle = match old {
            None => 1,
            Some((pid,ticks,cycle,last,state)) => {
                if state=="running" && (pid!=r.pid || ticks!=r.start_ticks || last>r.uptime_ms) {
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
        let r = observe()?;
        if self.conn.execute("UPDATE heartbeat SET state='stopped'
            WHERE id=1 AND pid=?1 AND start_ticks=?2 AND state='running'",
            params![r.pid,r.start_ticks])? != 1 { return Err(Error::NotOwner); }
        Ok(())
    }

    pub fn inspect(&self) -> Result<(Health,i64)> {
        let row: Option<(u32,i64,i64,i64,i64,String)> = self.conn.query_row(
            "SELECT pid,start_ticks,cycle,uptime_ms,available_kib,state FROM heartbeat WHERE id=1",[],
            |r| Ok((r.get(0)?,r.get(1)?,r.get(2)?,r.get(3)?,r.get(4)?,r.get(5)?))
        ).optional()?;
        let Some((pid,start,cycle,last,available,state))=row else {return Ok((Health::Missing,0));};
        if state=="stopped" {return Ok((Health::Stopped,cycle));}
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
