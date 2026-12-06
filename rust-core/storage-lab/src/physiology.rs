//! Isolated durable diagnostic coordinator. Not a productive model dispatcher.
use crate::{Error, Result, Store, life::{Ledger, Health, observe}, metabolism};
use rusqlite::{params, Connection, TransactionBehavior};
use std::{path::Path, time::Duration};
use triade_core::{adaptive::{Planner, Plan, Reason, Residency}, model_router::Inventory};

const APP_ID:i32=0x54525048;
const SCHEMA:&str="
CREATE TABLE decisions (
 id INTEGER PRIMARY KEY,
 observed_ms INTEGER NOT NULL CHECK(observed_ms>=0),
 kind TEXT NOT NULL CHECK(kind IN ('model_blocked','diagnostic')),
 state TEXT NOT NULL CHECK(state IN ('blocked','intent','verified','uncertain')),
 cycle INTEGER, mission INTEGER, result INTEGER,
 CHECK((kind='model_blocked' AND state='blocked') OR
       (kind='diagnostic' AND state IN ('intent','verified','uncertain'))),
 CHECK((state='verified' AND cycle IS NOT NULL AND mission IS NOT NULL AND result=42)
 OR (state<>'verified' AND cycle IS NULL AND mission IS NULL AND result IS NULL))
);
CREATE UNIQUE INDEX verified_cycle ON decisions(cycle) WHERE state='verified';
CREATE UNIQUE INDEX verified_mission ON decisions(mission) WHERE state='verified';
";

pub struct Journal {
    conn:Connection,
    // Separate SQLite reservation held throughout the coordinator lifetime.
    // Only cooperating writers are supported.
    _writer:Connection,
}
impl Journal {
    pub fn open(path:&Path)->Result<Self>{
        let mut name=path.as_os_str().to_os_string();
        name.push(".writer-lock.sqlite3");
        let lock=Connection::open(std::path::PathBuf::from(name))?;
        lock.busy_timeout(Duration::ZERO)?;
        lock.execute_batch("BEGIN IMMEDIATE")?;
        let mut conn=Connection::open(path)?;
        conn.busy_timeout(Duration::from_secs(5))?;
        let tx=conn.transaction_with_behavior(TransactionBehavior::Immediate)?;
        let id:i32=tx.query_row("PRAGMA application_id",[],|r|r.get(0))?;
        let version:i32=tx.query_row("PRAGMA user_version",[],|r|r.get(0))?;
        let count:i64=tx.query_row("SELECT count(*) FROM sqlite_schema WHERE name NOT LIKE 'sqlite_%'",[],|r|r.get(0))?;
        if id==0 && version==0 && count==0 {
            tx.pragma_update(None,"application_id",APP_ID)?;
            tx.pragma_update(None,"user_version",1)?;
            tx.execute_batch(SCHEMA)?;
        } else if id!=APP_ID || version!=1 {return Err(Error::ForeignDatabase);}
        tx.commit()?;
        conn.pragma_update(None,"journal_mode","WAL")?;
        conn.pragma_update(None,"synchronous","FULL")?;
        Ok(Self{conn,_writer:lock})
    }
    pub(crate) fn experience_entries(&self)->Result<Vec<(i64,String,String)>>{
        let mut stmt=self.conn.prepare("SELECT id,kind,state FROM decisions ORDER BY id LIMIT 513")?;
        let rows=stmt.query_map([],|r|Ok((r.get(0)?,r.get(1)?,r.get(2)?)))?;
        let entries=rows.collect::<std::result::Result<Vec<_>,_>>()?;
        if entries.len()>512{return Err(Error::Conflict);}
        Ok(entries)
    }
    pub fn count(&self,state:&str)->Result<i64>{
        Ok(self.conn.query_row("SELECT count(*) FROM decisions WHERE state=?1",[state],|r|r.get(0))?)
    }
    pub fn integrity(&self)->Result<String>{
        Ok(self.conn.query_row("PRAGMA integrity_check",[],|r|r.get(0))?)
    }
    /// Unknown application-level thermal/energy telemetry is not inferred from procfs.
    pub fn record_model_block(&self,planner:&mut Planner)->Result<()> {
        let now=observe()?.uptime_ms;
        if planner.plan(now as u64,None,Residency::Unknown,None,Inventory::default(),true,false)
            !=Plan::Wait(Reason::MissingTelemetry){return Err(Error::Conflict);}
        self.conn.execute("INSERT INTO decisions(observed_ms,kind,state) VALUES(?1,'model_blocked','blocked')",[now])?;
        Ok(())
    }
    /// No retry of an abandoned intent. Reconciliation happens only with the
    /// coordinator reservation and the existing life writer reservation.
    pub fn recover(&self,life:&mut Ledger,queue:&mut Store)->Result<usize>{
        life.reconcile_interrupted()?;
        queue.recover_expired("metabolic-lab",observe()?.uptime_ms/1000)?;
        Ok(self.conn.execute("UPDATE decisions SET state='uncertain' WHERE state='intent'",[])?)
    }
    pub fn diagnostic(&self,life:&mut Ledger,queue:&mut Store,interrupt:bool)->Result<i64>{
        if self.count("intent")?!=0{return Err(Error::Conflict);}
        let (health,_)=life.inspect()?;
        if !matches!(health,Health::Missing|Health::Stopped|Health::Interrupted){return Err(Error::Conflict);}
        self.conn.execute("INSERT INTO decisions(observed_ms,kind,state) VALUES(?1,'diagnostic','intent')",[observe()?.uptime_ms])?;
        let id=self.conn.last_insert_rowid();
        let receipt=metabolism::cycle(life,queue,true)?;
        // Deliberately abandon a committed runner result BEFORE journal verification.
        if interrupt{
            println!("PHYSIOLOGY_INTERRUPTION_ARMED mission={} result={}",receipt.mission,receipt.result);
            std::process::exit(77);
        }
        if receipt.result!=42 || queue.status("metabolic-lab",receipt.mission)?!=Some(("completed".into(),Some(42)))
            || life.inspect()? != (Health::Fresh,receipt.cycle){return Err(Error::Conflict);}
        life.stop()?;
        if self.conn.execute("UPDATE decisions SET state='verified',cycle=?1,mission=?2,result=?3 WHERE id=?4 AND state='intent'",
            params![receipt.cycle,receipt.mission,receipt.result,id])?!=1{return Err(Error::Conflict);}
        Ok(receipt.mission)
    }
}
