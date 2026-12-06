//! Central-owned registry: descriptors and bounded compiled duties, not generated code.
//! Trusted governance grants are a laboratory adapter, not authenticated identity.
use crate::{Error,Result};
use rusqlite::{Connection,params,OptionalExtension,TransactionBehavior};
use triade_core::governance::{self,Status,Effect};

pub(crate) const SCHEMA:&str="
CREATE TABLE neurons(
 id TEXT PRIMARY KEY, role TEXT NOT NULL CHECK(role IN ('creator','trainer','observer')),
 mission TEXT NOT NULL, source TEXT NOT NULL,
 status TEXT NOT NULL CHECK(status IN ('candidate','experimental','trusted_worker')),
 enabled INTEGER NOT NULL CHECK(enabled IN (0,1)),
 builtin INTEGER NOT NULL CHECK(builtin IN (0,1))
);
CREATE TABLE neuron_audit(
 seq INTEGER PRIMARY KEY, neuron TEXT NOT NULL REFERENCES neurons(id),
 action TEXT NOT NULL CHECK(action IN ('register','suspend','resume','observe')),
 reference TEXT NOT NULL
);
INSERT INTO neurons VALUES('creator','creator','Propose experimental hypotheses','builtin:creator','experimental',1,1);
INSERT INTO neurons VALUES('trainer','trainer','Assess independently supplied evidence','builtin:trainer','trusted_worker',1,1);
";
#[derive(Clone,Copy)]
pub struct GovernanceGrant<'a>{pub scope:&'a str,pub authorized:bool}
#[derive(Clone,Debug,PartialEq,Eq)]
pub struct Neuron {
    pub id:String,pub role:String,pub mission:String,pub source:String,
    pub status:Status,pub enabled:bool,pub builtin:bool,
}
pub(crate) fn valid(s:&str)->bool{!s.is_empty()&&s.len()<=96&&s.bytes().all(|b|b.is_ascii_alphanumeric()||matches!(b,b':'|b'.'|b'_'|b'-'))}
fn status(s:&str)->Result<Status>{match s{"candidate"=>Ok(Status::Candidate),"experimental"=>Ok(Status::Experimental),"trusted_worker"=>Ok(Status::TrustedWorker),_=>Err(Error::Conflict)}}
pub(crate) fn get(c:&Connection,id:&str)->Result<Option<Neuron>>{
    let row=c.query_row("SELECT id,role,mission,source,status,enabled,builtin FROM neurons WHERE id=?1",[id],|r|Ok((r.get::<_,String>(0)?,r.get::<_,String>(1)?,r.get::<_,String>(2)?,r.get::<_,String>(3)?,r.get::<_,String>(4)?,r.get::<_,bool>(5)?,r.get::<_,bool>(6)?))).optional()?;
    row.map(|(id,role,mission,source,s,enabled,builtin)|Ok(Neuron{id,role,mission,source,status:status(&s)?,enabled,builtin})).transpose()
}
pub(crate) fn require(c:&Connection,id:&str,role:&str,effect:Effect)->Result<()>{
    let n=get(c,id)?.ok_or(Error::NotOwner)?;
    if n.role!=role||!n.enabled||!governance::allows(n.status,effect,false){return Err(Error::NotOwner);}
    Ok(())
}
fn audit(c:&Connection,id:&str,action:&str,reference:&str)->Result<()>{
    if !valid(reference){return Err(Error::InvalidInput);}
    let count:i64=c.query_row("SELECT count(*) FROM neuron_audit",[],|r|r.get(0))?;
    if count>=1024{return Err(Error::Conflict);}
    c.execute("INSERT INTO neuron_audit(neuron,action,reference) VALUES(?1,?2,?3)",params![id,action,reference])?;
    Ok(())
}
pub(crate) fn register(c:&mut Connection,id:&str,mission:&str,source:&str)->Result<()>{
    if !valid(id)||!valid(source)||mission.trim().is_empty()||mission.len()>512||mission.chars().any(char::is_control)||mission.contains("<|"){return Err(Error::InvalidInput);}
    let tx=c.transaction_with_behavior(TransactionBehavior::Immediate)?;
    let count:i64=tx.query_row("SELECT count(*) FROM neurons",[],|r|r.get(0))?;
    if count>=128{return Err(Error::Conflict);}
    // Only a compiled read-only observer role exists for dynamic candidates.
    tx.execute("INSERT INTO neurons VALUES(?1,'observer',?2,?3,'candidate',1,0)",params![id,mission,source])?;
    audit(&tx,id,"register",source)?;
    tx.commit()?;
    Ok(())
}
pub(crate) fn enabled(c:&mut Connection,id:&str,value:bool,reference:&str)->Result<()>{
    let tx=c.transaction_with_behavior(TransactionBehavior::Immediate)?;
    if tx.execute("UPDATE neurons SET enabled=?1 WHERE id=?2 AND enabled!=?1",params![value,id])?!=1{return Err(Error::Conflict);}
    audit(&tx,id,if value{"resume"}else{"suspend"},reference)?;
    tx.commit()?;
    Ok(())
}
pub(crate) fn record_observation(c:&mut Connection,id:&str,reference:&str)->Result<()>{
    require(c,id,"observer",Effect::Observe)?;
    let tx=c.transaction_with_behavior(TransactionBehavior::Immediate)?;
    audit(&tx,id,"observe",reference)?;
    tx.commit()?;
    Ok(())
}
pub(crate) fn audit_count(c:&Connection,id:&str)->Result<i64>{
    Ok(c.query_row("SELECT count(*) FROM neuron_audit WHERE neuron=?1",[id],|r|r.get(0))?)
}
