//! Narrow C ABI for a separate Android instrumentation APK.
//! No production sessions, real evidence, arbitrary filesystem selection or model calls.
use std::{path::Path,panic::{catch_unwind,AssertUnwindSafe}};
use triade_storage_lab::{runtime::{Central,Grants},neuron_registry::GovernanceGrant};
use triade_core::{ontology::{Triple,Relation,Polarity,Answer},hybrid::ResultKind,
    trainer::{IndependentEvidence,Case,Expected},adaptive_qualia::Action};
fn t(a:&str,b:&str)->Triple{Triple{subject:a.into(),relation:Relation::IsA,object:b.into()}}
fn dispatch(root:&str,op:i32,reference:&str,input:&str)->Result<i32,()>{
    let scope="android-cognitive-lab";
    let g=Grants{scope,query:true,learning:matches!(op,1|3|4|6),diagnostic:false};
    let admin=GovernanceGrant{scope,authorized:true};
    let mut c=Central::open(Path::new(root),scope,g).map_err(|_|())?;
    match op{
        1=>{
            c.seed_from_trusted_adapter(g,"seed1",&t("perro","animal"),"fixture:source1","fixture:review1",1).map_err(|_|())?;
            c.seed_from_trusted_adapter(g,"seed2",&t("luna","individuo"),"fixture:source2","fixture:review2",2).map_err(|_|())?;
            c.seed_from_trusted_adapter(g,"seed3",&t("mineral","objeto"),"fixture:source3","fixture:review3",3).map_err(|_|())?;
            Ok(0)
        }
        2=>{
            let q=c.query(g,reference,input).map_err(|_|())?;
            if q.model_calls!=0{return Err(());}
            Ok(match q.kind{
                ResultKind::Symbolic{answer:Answer::Unknown,..}=>10,
                ResultKind::Symbolic{answer:Answer::Supported(p),..} if !p.is_empty()=>11,
                ResultKind::Symbolic{answer:Answer::Refuted(p),..} if !p.is_empty()=>12,
                ResultKind::Symbolic{answer:Answer::Conflict,..}=>13,
                ResultKind::Symbolic{answer:Answer::BudgetExceeded,..}=>14,
                ResultKind::Deferred|ResultKind::ResourceBlocked(_)=>15,
                _=>return Err(()),
            })
        }
        3=>{
            let target=t("luna","perro");
            c.stage_need(g,"lesson",&target).map_err(|_|())?;
            c.propose_target(g,"lesson",&target,"fixture:creator",4).map_err(|_|())?;
            Ok(0)
        }
        4=>{
            let evidence=[IndependentEvidence{claim_id:"lesson:hyp:0".into(),triple:t("luna","perro"),polarity:Polarity::Supports,reference:"fixture:independent".into()}];
            let cases=[Case{id:"direct".into(),query:t("luna","perro"),expected:Expected::Supported},
                Case{id:"transfer".into(),query:t("luna","animal"),expected:Expected::Supported},
                Case{id:"control".into(),query:t("luna","mineral"),expected:Expected::Unknown}];
            let receipt=c.assess_from_trusted_adapter(g,"lesson",5,&evidence,&cases).map_err(|_|())?;
            if !receipt.starts_with("ImprovedExperimental:1/3/3"){return Err(());}
            Ok(0)
        }
        5=>{
            let f=c.cognitive_frame(g,Some(&t("luna","perro"))).map_err(|_|())?;
            if f.adaptation.resolved_observations!=2||f.adaptation.resolved_targets!=1||!f.adaptation.advice.is_empty()
                ||f.crystal.reviewed_lessons!=1||!c.integrity(g).map_err(|_|())?{return Err(());}
            Ok(20)
        }
        6=>{c.revoke_review(g,admin,"rev","lesson:hyp:0","fixture:withdrawal",6).map_err(|_|())?;Ok(0)}
        7=>{
            let f=c.cognitive_frame(g,None).map_err(|_|())?;
            if !f.adaptation.advice.iter().any(|a|a.action==Action::ReviewKnowledge)||!c.integrity(g).map_err(|_|())?{return Err(());}
            Ok(21)
        }
        _=>Err(()),
    }
}
/// Safety: pointers refer to live C-owned arrays of the declared lengths,
/// valid until return. JNI adapter bounds and copies all Java inputs.
/// No raw pointer retained, no unwinding across C.
#[no_mangle]
pub unsafe extern "C" fn triade_cognitive_call(root:*const u8,root_len:usize,op:i32,authorized:i32,
    reference:*const u8,reference_len:usize,input:*const u8,input_len:usize)->i32{
    if authorized!=1{return -1;}
    if root.is_null()||reference.is_null()||input.is_null()||root_len==0||root_len>1024||reference_len>96||input_len>2048||!(1..=7).contains(&op){return -2;}
    catch_unwind(AssertUnwindSafe(||{
        let decode=|p:*const u8,n:usize|->Result<String,()>{
            let b=unsafe{std::slice::from_raw_parts(p,n)};
            if b.contains(&0){return Err(());}
            std::str::from_utf8(b).map(str::to_owned).map_err(|_|())
        };
        let Ok(root)=decode(root,root_len) else{return -2;};
        let Ok(reference)=decode(reference,reference_len) else{return -2;};
        let Ok(input)=decode(input,input_len) else{return -2;};
        dispatch(&root,op,&reference,&input).unwrap_or(-3)
    })).unwrap_or(-4)
}
