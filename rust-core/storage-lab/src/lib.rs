#![forbid(unsafe_code)]
//! Isolated SQLite mission queue. Only compiled, bounded, pure capabilities.
//! No connection to the installed profile database or production dispatcher.

pub mod education_archive;
mod engine_evidence_store;
pub mod life;
pub mod metabolism;
pub mod ontology_store;
pub mod android_ontology_lab;
pub mod physiology;
pub mod runtime;
mod curriculum_catalog;
pub mod neuron_registry;
pub mod hypothalamic_runtime;

use rusqlite::{params, Connection, OptionalExtension, TransactionBehavior};
use std::path::Path;
use std::time::Duration;
use triade_core::capability::Capability;

const APP_ID: i32 = 0x54524c42;
const SCHEMA: &str = "
CREATE TABLE IF NOT EXISTS missions (
    id INTEGER PRIMARY KEY,
    owner TEXT NOT NULL,
    idem TEXT NOT NULL,
    capability TEXT NOT NULL CHECK(capability IN ('arithmetic.sum.v1','arithmetic.compare.v1')),
    a INTEGER NOT NULL,
    b INTEGER NOT NULL,
    status TEXT NOT NULL CHECK(status IN (
        'pending','leased','running','recovered','dead_letter',
        'completion_uncertain','completed','cancelled'
    )),
    attempt INTEGER NOT NULL DEFAULT 0 CHECK(attempt >= 0),
    max_attempts INTEGER NOT NULL CHECK(max_attempts BETWEEN 1 AND 10),
    generation INTEGER NOT NULL DEFAULT 0 CHECK(generation >= 0),
    worker TEXT,
    expires_at INTEGER,
    result INTEGER,
    verifier TEXT,
    UNIQUE(owner, idem),
    CHECK((status = 'completed') = (result IS NOT NULL)),
    CHECK((status = 'completed') = (verifier IS NOT NULL)),
    CHECK((status IN ('leased','running')) = (worker IS NOT NULL)),
    CHECK((status IN ('leased','running')) = (expires_at IS NOT NULL))
);
CREATE INDEX IF NOT EXISTS queue_ready ON missions(owner,status,id);
";

#[derive(Debug)]
pub enum Error {
    Sql(rusqlite::Error),
    ForeignDatabase,
    InvalidInput,
    Conflict,
    NotOwner,
    WrongResult,
    DiagnosticDenied(metabolism::ProbeDecision),
    DiagnosticOverBudget,
    Overflow,
}

impl From<rusqlite::Error> for Error {
    fn from(error: rusqlite::Error) -> Self {
        Self::Sql(error)
    }
}

pub type Result<T> = std::result::Result<T, Error>;

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Token {
    id: i64,
    owner: String,
    worker: String,
    generation: i64,
}

impl Token {
    pub fn id(&self) -> i64 {
        self.id
    }
}

pub struct Store {
    conn: Connection,
}

fn valid(value: &str) -> bool {
    !value.trim().is_empty() && value.len() <= 128
}

fn expiry(now: i64, ttl: i64) -> Result<i64> {
    if now < 0 || !(1..=3600).contains(&ttl) {
        return Err(Error::InvalidInput);
    }
    now.checked_add(ttl).ok_or(Error::Overflow)
}

impl Store {
    pub fn open(path: &Path) -> Result<Self> {
        let mut conn = Connection::open(path)?;
        conn.busy_timeout(Duration::from_secs(5))?;
        // Serialize identification and initialization. Refuse a foreign DB
        // before changing its schema or journal mode.
        let tx = conn.transaction_with_behavior(TransactionBehavior::Immediate)?;
        let app_id: i32 = tx.query_row("PRAGMA application_id", [], |row| row.get(0))?;
        let count: i64 = tx.query_row(
            "SELECT count(*) FROM sqlite_schema WHERE name NOT LIKE 'sqlite_%'",
            [],
            |row| row.get(0),
        )?;
        let version: i32 = tx.query_row("PRAGMA user_version", [], |row| row.get(0))?;
        if app_id == 0 && count == 0 && version == 0 {
            tx.pragma_update(None, "application_id", APP_ID)?;
            tx.pragma_update(None, "user_version", 2)?;
            tx.execute_batch(SCHEMA)?;
        } else if app_id != APP_ID || version != 2 {
            return Err(Error::ForeignDatabase);
        }
        tx.commit()?;
        conn.pragma_update(None, "journal_mode", "WAL")?;
        conn.pragma_update(None, "synchronous", "FULL")?;
        Ok(Self { conn })
    }

    pub fn enqueue(
        &mut self,
        owner: &str,
        key: &str,
        a: i64,
        b: i64,
        max_attempts: i64,
    ) -> Result<i64> {
        self.enqueue_capability(owner, key, Capability::SumV1.id(), a, b, max_attempts)
    }

    pub fn enqueue_capability(
        &mut self,
        owner: &str,
        key: &str,
        capability: &str,
        a: i64,
        b: i64,
        max_attempts: i64,
    ) -> Result<i64> {
        let capability = Capability::parse(capability).ok_or(Error::InvalidInput)?;
        if !valid(owner) || !valid(key) || !(1..=10).contains(&max_attempts) {
            return Err(Error::InvalidInput);
        }
        capability.execute(a, b).ok_or(Error::Overflow)?;
        let tx = self.conn.transaction_with_behavior(TransactionBehavior::Immediate)?;
        tx.execute(
            "INSERT INTO missions(owner,idem,capability,a,b,status,max_attempts)
             VALUES(?1,?2,?3,?4,?5,'pending',?6)
             ON CONFLICT(owner,idem) DO NOTHING",
            params![owner, key, capability.id(), a, b, max_attempts],
        )?;
        let row: (i64, i64, i64, i64, String) = tx.query_row(
            "SELECT id,a,b,max_attempts,capability FROM missions WHERE owner=?1 AND idem=?2",
            params![owner, key],
            |r| Ok((r.get(0)?, r.get(1)?, r.get(2)?, r.get(3)?, r.get(4)?)),
        )?;
        if (row.1, row.2, row.3) != (a, b, max_attempts) || row.4 != capability.id() {
            return Err(Error::Conflict);
        }
        tx.commit()?;
        Ok(row.0)
    }

    pub fn claim(
        &mut self,
        owner: &str,
        worker: &str,
        now: i64,
        ttl: i64,
    ) -> Result<Option<Token>> {
        if !valid(owner) || !valid(worker) {
            return Err(Error::InvalidInput);
        }
        let expires = expiry(now, ttl)?;
        let tx = self.conn.transaction_with_behavior(TransactionBehavior::Immediate)?;
        let row: Option<(i64, i64)> = tx
            .query_row(
                "SELECT id,generation FROM missions WHERE owner=?1
                 AND status IN ('pending','recovered') AND attempt<max_attempts
                 ORDER BY id LIMIT 1",
                [owner],
                |r| Ok((r.get(0)?, r.get(1)?)),
            )
            .optional()?;
        let Some((id, previous)) = row else {
            tx.commit()?;
            return Ok(None);
        };
        let generation = previous.checked_add(1).ok_or(Error::Overflow)?;
        let changed = tx.execute(
            "UPDATE missions SET status='leased',worker=?1,expires_at=?2,
             attempt=attempt+1,generation=?3 WHERE id=?4 AND owner=?5
             AND generation=?6 AND status IN ('pending','recovered')",
            params![worker, expires, generation, id, owner, previous],
        )?;
        if changed != 1 {
            return Err(Error::Conflict);
        }
        tx.commit()?;
        Ok(Some(Token {
            id,
            owner: owner.to_owned(),
            worker: worker.to_owned(),
            generation,
        }))
    }

    pub fn start(&mut self, token: &Token, now: i64) -> Result<()> {
        self.owned_transition(token, now, "running")
    }

    pub fn cancel_unstarted(&mut self, token: &Token, now: i64) -> Result<()> {
        self.owned_transition(token, now, "cancelled")
    }

    fn owned_transition(&mut self, token: &Token, now: i64, status: &str) -> Result<()> {
        if now < 0 {
            return Err(Error::InvalidInput);
        }
        let changed = self.conn.execute(
            "UPDATE missions SET status=?1,
             worker=CASE WHEN ?1='cancelled' THEN NULL ELSE worker END,
             expires_at=CASE WHEN ?1='cancelled' THEN NULL ELSE expires_at END
             WHERE id=?2 AND owner=?3 AND worker=?4 AND generation=?5
             AND status='leased' AND expires_at>?6",
            params![status, token.id, token.owner, token.worker, token.generation, now],
        )?;
        if changed != 1 {
            return Err(Error::NotOwner);
        }
        Ok(())
    }

    pub fn renew(&mut self, token: &Token, now: i64, ttl: i64) -> Result<()> {
        let expires = expiry(now, ttl)?;
        let changed = self.conn.execute(
            "UPDATE missions SET expires_at=?1 WHERE id=?2 AND owner=?3
             AND worker=?4 AND generation=?5 AND status IN ('leased','running')
             AND expires_at>?6",
            params![expires, token.id, token.owner, token.worker, token.generation, now],
        )?;
        if changed != 1 {
            return Err(Error::NotOwner);
        }
        Ok(())
    }

    pub fn recover_expired(&mut self, owner: &str, now: i64) -> Result<usize> {
        if !valid(owner) || now < 0 {
            return Err(Error::InvalidInput);
        }
        Ok(self.conn.execute(
            "UPDATE missions SET status=CASE
                WHEN status='running' THEN 'completion_uncertain'
                WHEN attempt>=max_attempts THEN 'dead_letter'
                ELSE 'recovered' END, worker=NULL,expires_at=NULL
             WHERE owner=?1 AND status IN ('leased','running') AND expires_at<=?2",
            params![owner, now],
        )?)
    }

    /// Actual bounded computation. No external effect is performed.
    pub fn calculate(&self, token: &Token, now: i64) -> Result<i64> {
        if now < 0 {
            return Err(Error::InvalidInput);
        }
        let (a, b, id) = self.operands(token, now)?;
        Capability::parse(&id)
            .ok_or(Error::InvalidInput)?
            .execute(a, b)
            .ok_or(Error::Overflow)
    }

    fn operands(&self, token: &Token, now: i64) -> Result<(i64, i64, String)> {
        self.conn
            .query_row(
                "SELECT a,b,capability FROM missions WHERE id=?1 AND owner=?2 AND worker=?3
                 AND generation=?4 AND status='running' AND expires_at>?5",
                params![token.id, token.owner, token.worker, token.generation, now],
                |r| Ok((r.get(0)?, r.get(1)?, r.get(2)?)),
            )
            .optional()?
            .ok_or(Error::NotOwner)
    }

    /// Verify from persisted inputs, not caller-supplied claims. Result and
    /// completion marker commit atomically; never certifies external effects.
    pub fn complete(&mut self, token: &Token, now: i64, result: i64) -> Result<()> {
        if now < 0 {
            return Err(Error::InvalidInput);
        }
        let tx = self.conn.transaction_with_behavior(TransactionBehavior::Immediate)?;
        let (a, b, id): (i64, i64, String) = tx
            .query_row(
                "SELECT a,b,capability FROM missions WHERE id=?1 AND owner=?2 AND worker=?3
                 AND generation=?4 AND status='running' AND expires_at>?5",
                params![token.id, token.owner, token.worker, token.generation, now],
                |r| Ok((r.get(0)?, r.get(1)?, r.get(2)?)),
            )
            .optional()?
            .ok_or(Error::NotOwner)?;
        let capability = Capability::parse(&id).ok_or(Error::InvalidInput)?;
        if !capability.verify(a, b, result) {
            return Err(Error::WrongResult);
        }
        let changed = tx.execute(
            "UPDATE missions SET status='completed',result=?1,
             verifier=?2,worker=NULL,expires_at=NULL
             WHERE id=?3 AND owner=?4 AND worker=?5 AND generation=?6
             AND status='running' AND expires_at>?7",
            params![result, capability.verifier(), token.id, token.owner, token.worker, token.generation, now],
        )?;
        if changed != 1 {
            return Err(Error::NotOwner);
        }
        tx.commit()?;
        Ok(())
    }

    pub fn status(&self, owner: &str, id: i64) -> Result<Option<(String, Option<i64>)>> {
        Ok(self.conn.query_row(
            "SELECT status,result FROM missions WHERE owner=?1 AND id=?2",
            params![owner, id],
            |r| Ok((r.get(0)?, r.get(1)?)),
        ).optional()?)
    }

    pub fn integrity(&self) -> Result<String> {
        Ok(self.conn.query_row("PRAGMA integrity_check", [], |r| r.get(0))?)
    }
}
