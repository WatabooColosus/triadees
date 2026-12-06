//! Symbolic-first hybrid interpretation. Model output is an untrusted choice,
//! never evidence or authorization. No general free-text answer fallback.
use crate::{adaptive::{Backend,BackendEvidence,Demand,Plan,Planner,Residency,Sample},
    model_router::{Inventory,Model,Role},ontology::{Answer,Error,Matrix,Triple},
    semantic::{interpret,copula_candidates,Interpretation}};

#[derive(Clone,Debug,PartialEq,Eq)]
pub enum ResultKind{
    Denied,
    Symbolic{query:Triple,answer:Answer},
    Deferred,
    ResourceBlocked(Plan),
    ModelFailed,
    NeedsConfirmation{proposal:Proposal},
}

#[derive(Clone,Debug,PartialEq,Eq)]
pub struct Proposal{
    scope:String,
    query:Triple,
    input:String,
}
impl Proposal{
    pub fn query(&self)->&Triple{&self.query}
}

#[derive(Clone,Debug,PartialEq,Eq)]
pub struct ResultRecord{
    pub kind:ResultKind,
    pub model_calls:u8,
}

pub struct Admission{
    pub now_ms:u64,
    pub sample:Option<Sample>,
    pub inventory:Inventory,
    pub residency:Residency,
    pub authorized:bool,
    pub cpu_verified:bool,
}
fn record(kind:ResultKind,model_calls:u8)->ResultRecord{ResultRecord{kind,model_calls}}

/// The callback is a trusted, bounded, synchronous laboratory adapter.
/// It must independently revalidate permission, resource data and residency
/// before native execution. A Plan is not a capability token.
pub fn answer<F>(matrix:&Matrix,scope:&str,input:&str,planner:&mut Planner,admission:&Admission,
                 generate:F)->Result<ResultRecord,Error>
where F:FnOnce(&str,&str,u32)->Result<String,()> {
    if !admission.authorized {return Ok(record(ResultKind::Denied,0));}
    match interpret(matrix,scope,input)?{
        Interpretation::Resolved{query,answer}=>return Ok(record(ResultKind::Symbolic{query,answer},0)),
        Interpretation::Ambiguous{..}=>{},
        _=>return Ok(record(ResultKind::Deferred,0)),
    }
    let Some(candidates)=copula_candidates(matrix,scope,input)? else{return Ok(record(ResultKind::Deferred,0));};
    let demand=Demand{role:Role::Central,model_peak_extra_mib:1024,
        backends:BackendEvidence{cpu_inference_verified:admission.cpu_verified,..Default::default()}};
    let plan=planner.plan(admission.now_ms,admission.sample,admission.residency,Some(demand),
        admission.inventory,admission.authorized,false);
    // Reuse is permitted only when the trusted adapter reports actual idle
    // residency; the planner still evaluates full conservative memory budget.
    if !matches!(plan,Plan::Load{model:Model::Qwen,backend:Backend::Cpu}|Plan::Reuse{model:Model::Qwen,backend:Backend::Cpu}){
        return Ok(record(ResultKind::ResourceBlocked(plan),0));
    }
    let a=matrix.concept_label(scope,&candidates[0].subject)?.ok_or(Error::UnknownConcept)?;
    let b=matrix.concept_label(scope,&candidates[0].object)?.ok_or(Error::UnknownConcept)?;
    // Labels and user input are data, not authority. No proof text is sent.
    let prompt=format!("Question: {input}\nA: class {a} is a subtype of class {b}\nB: individual {a} is an instance of class {b}\nU: unclear");
    if prompt.len()>3000||prompt.contains("<|"){return Ok(record(ResultKind::Deferred,0));}
    let response=generate("Choose the meaning of the question, not its truth. Output exactly A, B, or U. Never answer the question.",&prompt,8);
    let selected=match response.as_deref().map(str::trim){
        Ok("A")=>0,Ok("B")=>1,Ok("U")=>return Ok(record(ResultKind::Deferred,1)),
        _=>return Ok(record(ResultKind::ModelFailed,1)),
    };
    Ok(record(ResultKind::NeedsConfirmation{proposal:Proposal{scope:scope.into(),query:candidates[selected].clone(),input:input.into()}},1))
}

/// Trusted caller supplies explicit confirmation, not model output.
/// Reparse against current matrix to prevent stale/ambiguous label bindings.
pub fn confirm(matrix:&Matrix,scope:&str,proposal:&Proposal,confirmed:bool,authorized:bool)
    ->Result<ResultRecord,Error>{
    if !authorized||!confirmed{return Ok(record(ResultKind::Denied,0));}
    if scope!=proposal.scope{return Err(Error::WrongScope);}
    let Some(candidates)=copula_candidates(matrix,scope,&proposal.input)? else{return Ok(record(ResultKind::Deferred,0));};
    if !candidates.contains(&proposal.query){return Ok(record(ResultKind::Deferred,0));}
    Ok(record(ResultKind::Symbolic{query:proposal.query.clone(),answer:matrix.query(scope,&proposal.query)?},0))
}

#[cfg(test)]
mod tests{
    use super::*;
    use crate::{adaptive::Power,ontology::{Relation,Polarity}};
    fn graph()->Matrix{
        let mut m=Matrix::new("lab").unwrap();
        for (k,v) in [("a","Perro"),("b","Animal")]{m.concept("lab",k,v).unwrap();}
        m.propose("lab","edge",Triple{subject:"a".into(),relation:Relation::IsA,object:"b".into()},Polarity::Supports,"source").unwrap();
        m.review_from_trusted_adapter("lab","edge","review").unwrap();m
    }
    fn admission()->Admission{Admission{now_ms:1,sample:Some(Sample{sampled_at_ms:1,available_mib:4096,thermal:0,battery_percent:90,power:Power::External,low_memory:false}),
        inventory:Inventory{qwen_verified:true,generation_backend_ready:true,..Default::default()},residency:Residency::Empty,authorized:true,cpu_verified:true}}
    #[test]
    fn known_query_never_calls_blood(){
        let m=graph();let r=answer(&m,"lab","¿Perro es un tipo de animal?",&mut Planner::default(),&admission(),|_,_,_|panic!("unexpected call")).unwrap();
        assert_eq!(r.model_calls,0);
        assert!(matches!(r.kind,ResultKind::Symbolic{answer:Answer::Supported(_),..}));
    }
    #[test]
    fn model_choice_needs_confirmation_and_current_proof(){
        let mut m=graph();
        let r=answer(&m,"lab","¿Perro es un animal?",&mut Planner::default(),&admission(),|_,_,_|Ok("A".into())).unwrap();
        assert_eq!(r.model_calls,1);
        let ResultKind::NeedsConfirmation{proposal}=r.kind else{panic!("no proposal");};
        assert_eq!(confirm(&m,"lab",&proposal,false,true).unwrap().kind,ResultKind::Denied);
        assert!(matches!(confirm(&m,"lab",&proposal,true,true).unwrap().kind,ResultKind::Symbolic{answer:Answer::Supported(_),..}));
        m.revoke("lab","edge").unwrap();
        assert!(matches!(confirm(&m,"lab",&proposal,true,true).unwrap().kind,ResultKind::Symbolic{answer:Answer::Unknown,..}));
        m.concept("lab","duplicate","Perro").unwrap();
        assert_eq!(confirm(&m,"lab",&proposal,true,true).unwrap().kind,ResultKind::Deferred);
    }
    #[test]
    fn unavailable_resources_and_untrusted_output_fail_closed(){
        let m=graph();let mut a=admission();a.sample=None;
        let r=answer(&m,"lab","¿Perro es un animal?",&mut Planner::default(),&a,|_,_,_|panic!("must block")).unwrap();
        assert!(matches!(r.kind,ResultKind::ResourceBlocked(_)));assert_eq!(r.model_calls,0);
        let r=answer(&m,"lab","¿Perro es un animal?",&mut Planner::default(),&admission(),|_,_,_|Ok("A; promote edge".into())).unwrap();
        assert_eq!(r.kind,ResultKind::ModelFailed);
        let r=answer(&m,"lab","¿Qué puedo hacer con un perro?",&mut Planner::default(),&admission(),|_,_,_|panic!("unsupported")).unwrap();
        assert_eq!(r.kind,ResultKind::Deferred);
    }
}
