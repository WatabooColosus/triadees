//! Laboratory archive of a single fixed teaching rubric. Raw outputs are
//! re-scored on import AND read. This is not an authenticated evidence issuer.
use crate::{Error, Result};
use rusqlite::{params, Connection, OptionalExtension, TransactionBehavior};
use std::path::Path;
use std::time::Duration;
use triade_core::education::{evaluate, Decision, Evaluation, Measurement};

const APP_ID: i32 = 0x54524544;
const RUBRIC: &str = "luma-inventory-v1";
const MODEL: &str = "74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db";
const LESSON: &str = "In the fictional Luma inventory, objects with a copper seal go to shelf NORI. Objects with a silver seal go to shelf VEK.";
const SPEC: &str = "candidate=neurona_transferencia_conceptual_lab\nmission=apply fictional inventory rules to unseen examples\ndomain=learning\nstatus=candidate\nweights_changed=false\n";
const CASES: [(&str, &str); 5] = [
    ("c1", "NORI"), ("c2", "VEK"), ("c3", "VEK"), ("c4", "NORI"), ("c5", "NORI"),
];
const PRE: [&str; 5] = ["pre1", "pre2", "pre3", "pre4", "pre5"];
const POST: [&str; 5] = ["post1", "post2", "post3", "post4", "post5"];
const SCHEMA: &str = "
CREATE TABLE education_archive (
    owner TEXT NOT NULL,
    session TEXT NOT NULL,
    rubric TEXT NOT NULL,
    model TEXT NOT NULL,
    specification TEXT NOT NULL,
    lesson TEXT NOT NULL,
    raw_pre TEXT NOT NULL,
    raw_post TEXT NOT NULL,
    baseline INTEGER NOT NULL CHECK(baseline BETWEEN 0 AND 10000),
    post INTEGER NOT NULL CHECK(post BETWEEN 0 AND 10000),
    decision TEXT NOT NULL,
    production INTEGER NOT NULL DEFAULT 0 CHECK(production=0),
    PRIMARY KEY(owner,session)
) WITHOUT ROWID;
";

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Evidence {
    pub specification: String,
    pub lesson: String,
    pub pre: String,
    pub post: String,
}

fn identifier(s: &str) -> bool {
    !s.is_empty() && s.len() <= 128 && s.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'-' || b == b'_')
}

fn observations(raw: &str, post: bool) -> Result<Vec<Measurement<'static>>> {
    if raw.len() > 65536 || raw.lines().count() != CASES.len() {
        return Err(Error::InvalidInput);
    }
    raw.lines().enumerate().map(|(i, row)| {
        let mut fields = row.split('\t');
        let (case, expected) = CASES[i];
        if fields.next() != Some(case) {
            return Err(Error::InvalidInput);
        }
        let tokens: u32 = fields.next().ok_or(Error::InvalidInput)?.parse().map_err(|_| Error::InvalidInput)?;
        let encoded = fields.next().ok_or(Error::InvalidInput)?;
        if fields.next().is_some() || !(1..=16).contains(&tokens) || encoded.is_empty()
            || encoded.len() > 8192 || encoded.len() % 2 != 0
            || !encoded.bytes().all(|b| b.is_ascii_hexdigit()) {
            return Err(Error::InvalidInput);
        }
        let bytes: Vec<u8> = (0..encoded.len()).step_by(2)
            .map(|j| u8::from_str_radix(&encoded[j..j+2], 16).map_err(|_| Error::InvalidInput))
            .collect::<Result<_>>()?;
        let output = String::from_utf8(bytes).map_err(|_| Error::InvalidInput)?;
        let correct = output.trim().trim_matches(|c: char| matches!(c, '.' | '`' | '"' | '\'')).eq_ignore_ascii_case(expected);
        Ok(Measurement {
            run: if post { POST[i] } else { PRE[i] },
            case,
            score: if correct { 10000 } else { 0 },
            measured_at: if post { 3 } else { 1 },
        })
    }).collect()
}

fn assessment(evidence: &Evidence) -> Result<Evaluation> {
    if evidence.specification != SPEC || evidence.lesson != LESSON {
        return Err(Error::InvalidInput);
    }
    let pre = observations(&evidence.pre, false)?;
    let post = observations(&evidence.post, true)?;
    let evaluation = evaluate(&pre, &post, 2);
    if matches!(evaluation.decision, Decision::Invalid | Decision::Insufficient) {
        return Err(Error::InvalidInput);
    }
    Ok(evaluation)
}

pub struct Archive {
    conn: Connection,
}

impl Archive {
    pub fn open(path: &Path) -> Result<Self> {
        let mut conn = Connection::open(path)?;
        conn.busy_timeout(Duration::from_secs(5))?;
        let tx = conn.transaction_with_behavior(TransactionBehavior::Immediate)?;
        let id: i32 = tx.query_row("PRAGMA application_id", [], |r| r.get(0))?;
        let version: i32 = tx.query_row("PRAGMA user_version", [], |r| r.get(0))?;
        let tables: i64 = tx.query_row("SELECT count(*) FROM sqlite_schema WHERE name NOT LIKE 'sqlite_%'", [], |r| r.get(0))?;
        if id == 0 && version == 0 && tables == 0 {
            tx.pragma_update(None, "application_id", APP_ID)?;
            tx.pragma_update(None, "user_version", 1)?;
            tx.execute_batch(SCHEMA)?;
        } else if id != APP_ID || version != 1 {
            return Err(Error::ForeignDatabase);
        }
        tx.commit()?;
        conn.pragma_update(None, "journal_mode", "WAL")?;
        conn.pragma_update(None, "synchronous", "FULL")?;
        Ok(Self { conn })
    }

    pub fn record(&mut self, owner: &str, session: &str, evidence: &Evidence) -> Result<Evaluation> {
        if !identifier(owner) || !identifier(session) {
            return Err(Error::InvalidInput);
        }
        let result = assessment(evidence)?;
        let baseline = result.baseline.ok_or(Error::InvalidInput)?;
        let post = result.post.ok_or(Error::InvalidInput)?;
        let decision = format!("{:?}", result.decision);
        let tx = self.conn.transaction_with_behavior(TransactionBehavior::Immediate)?;
        tx.execute(
            "INSERT INTO education_archive(owner,session,rubric,model,specification,lesson,raw_pre,raw_post,baseline,post,decision)
             VALUES(?1,?2,?3,?4,?5,?6,?7,?8,?9,?10,?11)
             ON CONFLICT(owner,session) DO NOTHING",
            params![owner,session,RUBRIC,MODEL,evidence.specification,evidence.lesson,evidence.pre,evidence.post,baseline,post,decision],
        )?;
        let stored = Self::read(&tx, owner, session)?.ok_or(Error::Conflict)?;
        if stored.0 != *evidence || stored.1 != result {
            return Err(Error::Conflict);
        }
        tx.commit()?;
        Ok(result)
    }

    fn read(conn: &Connection, owner: &str, session: &str) -> Result<Option<(Evidence, Evaluation)>> {
        let row = conn.query_row(
            "SELECT specification,lesson,raw_pre,raw_post,baseline,post,decision,rubric,model,production
             FROM education_archive WHERE owner=?1 AND session=?2",
            params![owner,session],
            |r| Ok((Evidence {
                specification:r.get(0)?, lesson:r.get(1)?, pre:r.get(2)?, post:r.get(3)?
            }, r.get::<_,u16>(4)?,r.get::<_,u16>(5)?,r.get::<_,String>(6)?,r.get::<_,String>(7)?,r.get::<_,String>(8)?,r.get::<_,i64>(9)?)),
        ).optional()?;
        let Some((e,b,p,d,rubric,model,production)) = row else { return Ok(None); };
        let calculated = assessment(&e)?;
        if rubric != RUBRIC || model != MODEL || production != 0 ||
            calculated.baseline != Some(b) || calculated.post != Some(p) ||
            format!("{:?}",calculated.decision) != d {
            return Err(Error::Conflict);
        }
        Ok(Some((e,calculated)))
    }

    pub fn recover(&self, owner: &str, session: &str) -> Result<Option<Evaluation>> {
        if !identifier(owner) || !identifier(session) {
            return Err(Error::InvalidInput);
        }
        Ok(Self::read(&self.conn,owner,session)?.map(|(_,result)|result))
    }

    /// Derive feedback exclusively from a re-scored archived session.
    /// No packet is committed to the production store or dispatched.
    pub fn feedback(&self, owner: &str, session: &str) -> Result<Option<triade_core::qualia::Feedback>> {
        let Some(evaluation) = self.recover(owner, session)? else { return Ok(None); };
        let evidence = format!("archive:{session}");
        Ok(Some(triade_core::qualia::education_feedback(owner, session, &evidence, evaluation)
            .map_err(|_| Error::InvalidInput)?))
    }

    pub fn integrity(&self) -> Result<String> {
        Ok(self.conn.query_row("PRAGMA integrity_check", [], |r| r.get(0))?)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    fn fixture() -> Evidence {
        Evidence {
            specification: SPEC.into(),
            lesson: LESSON.into(),
            pre: CASES.iter().map(|(c,_)|format!("{c}\t1\t554e4b4e4f574e\n")).collect(),
            post: CASES.iter().map(|(c,e)|format!("{c}\t2\t{}\n",if *e=="NORI" {"4e4f5249"} else {"56454b"})).collect(),
        }
    }

    #[test]
    fn archive_fixture_is_idempotent_and_scoped() {
        let mut a=Archive::open(Path::new(":memory:")).unwrap();
        let e=fixture();
        let r=a.record("owner-a","session-1",&e).unwrap();
        assert_eq!(r.decision,Decision::ImprovedExperimental);
        assert_eq!(a.record("owner-a","session-1",&e).unwrap(),r);
        assert_eq!(a.recover("owner-b","session-1").unwrap(),None);
        let mut altered=e.clone();
        altered.post=altered.post.replace("4e4f5249","554e4b4e4f574e");
        assert!(matches!(a.record("owner-a","session-1",&altered),Err(Error::Conflict)));
        assert_eq!(a.recover("owner-a","session-1").unwrap(),Some(r));
        assert_eq!(a.integrity().unwrap(),"ok");
    }

    #[test]
    fn rejects_invalid_evidence_and_inconsistent_derived_score() {
        let mut a=Archive::open(Path::new(":memory:")).unwrap();
        let mut e=fixture();
        e.post=e.post.replace("c1","c2");
        assert!(a.record("a","s",&e).is_err());
        assert_eq!(a.recover("a","s").unwrap(),None);
        a.record("a","s",&fixture()).unwrap();
        a.conn.execute("UPDATE education_archive SET post=0",[]).unwrap();
        assert!(matches!(a.recover("a","s"),Err(Error::Conflict)));
    }
}
