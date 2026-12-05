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
        8=>{
            let f=c.cognitive_frame(g,None).map_err(|_|())?;
            let count=f.history.episodes.iter().filter(|e|e.kind==triade_core::crystal::EpisodeKind::Blood&&matches!(e.outcome,triade_core::crystal::EpisodeOutcome::ProposedInterpretation|triade_core::crystal::EpisodeOutcome::Abstained)).count();
            if count!=3{return Err(());} Ok(22)
        }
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
    if root.is_null()||reference.is_null()||input.is_null()||root_len==0||root_len>1024||reference_len>96||input_len>2048||!(1..=8).contains(&op){return -2;}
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

type Generate=unsafe extern "C" fn(*const std::ffi::c_char,*const std::ffi::c_char,*const std::ffi::c_char,i32,*mut u8,usize,*mut i32)->i32;
/// Bounded one-shot laboratory ABI. C owns valid arrays for this call.
#[no_mangle]
pub unsafe extern "C" fn triade_cognitive_blood(root:*const u8,root_len:usize,model:*const u8,model_len:usize,
    reference:*const u8,reference_len:usize,input:*const u8,input_len:usize,now:i64,sampled:i64,ram:i64,
    thermal:i32,battery:i32,plugged:i32,low:i32,verified:i32,authorized:i32,resident:i32,generate:Generate)->i32{
    use triade_core::{adaptive::{Power,Sample,Residency,Backend},hybrid::Admission,model_router::{Inventory,Model}};
    use std::ffi::CString;
    if authorized!=1{return -1;}
    if verified!=1{return -5;}
    if [root,model,reference,input].iter().any(|p|p.is_null())||root_len==0||root_len>1024||model_len==0||model_len>1024||reference_len>96||input_len>2048{return -2;}
    catch_unwind(AssertUnwindSafe(||{
        let read=|p,n|std::str::from_utf8(unsafe{std::slice::from_raw_parts(p,n)}).ok().filter(|s|!s.contains('\0')).map(str::to_owned);
        let (Some(root),Some(model),Some(reference),Some(input))=(read(root,root_len),read(model,model_len),read(reference,reference_len),read(input,input_len)) else{return -2;};
        let sample=if now>=0&&sampled>=0&&ram>=0&&(0..=6).contains(&thermal)&&(0..=100).contains(&battery)&&(0..=1).contains(&plugged)&&(0..=1).contains(&low){
            Some(Sample{sampled_at_ms:sampled as u64,available_mib:ram as u64,thermal:thermal as u8,battery_percent:battery as u8,power:if plugged==1{Power::External}else{Power::Battery},low_memory:low==1})
        }else{None};
        let admission=Admission{now_ms:now.max(0) as u64,sample,inventory:Inventory{qwen_verified:true,generation_backend_ready:true,..Default::default()},residency:match resident{0=>Residency::Empty,1=>Residency::Idle{model:Model::Qwen,backend:Backend::Cpu,idle_since_ms:now.max(0) as u64},_=>Residency::Unknown},authorized:true,cpu_verified:true};
        let g=Grants{scope:"android-cognitive-lab",query:true,learning:false,diagnostic:false};
        let Ok(mut c)=Central::open(Path::new(&root),g.scope,g) else{return -3;};
        let result=c.hybrid_query(g,&reference,&input,&admission,|system,prompt,limit|{
            let path=CString::new(model).map_err(|_|())?;
            let sys=CString::new(system).map_err(|_|())?;
            let prompt=CString::new(prompt).map_err(|_|())?;
            let mut out=vec![0u8;65536];let mut stats=[0i32;5];
            let size=unsafe{generate(path.as_ptr(),sys.as_ptr(),prompt.as_ptr(),limit as i32,out.as_mut_ptr(),out.len(),stats.as_mut_ptr())};
            if size<=0||size as usize>out.len()||!(1..=512).contains(&stats[0])||stats[1]<1||stats[1]>limit as i32||stats[2..]!=[2,0,1024]{return Err(());}
            out.truncate(size as usize);String::from_utf8(out).map_err(|_|())
        });
        let Ok(result)=result else{return -3;};
        match (result.model_calls,result.kind){
            (0,ResultKind::Symbolic{..})=>30,
            (0,ResultKind::ResourceBlocked(_))=>31,
            (1,ResultKind::NeedsConfirmation{..})=>40,
            (1,ResultKind::Deferred)=>41,
            (1,ResultKind::ModelFailed)=>42,
            _=>-6,
        }
    })).unwrap_or(-4)
}

// Dedicated heartbeat ledger for the foreground supervisor. It is distinct
// from Central's bounded Runner diagnostic ledger to avoid writer contention.
use std::sync::Mutex;
use std::path::PathBuf;
use triade_storage_lab::life::{Ledger,Health};
use triade_core::{adaptive::{Planner,Plan,Residency,Sample,Power,Backend},model_router::{Inventory,Model}};
struct Supervisor { root:PathBuf, ledger:Ledger, planner:Planner }
static SUPERVISOR:Mutex<Option<Supervisor>>=Mutex::new(None);
fn pulse(root:&Path,op:i32,now:i64,ram:i64,thermal:i32,battery:i32,plugged:i32,low:i32,resident:i32)->Result<i64,()>{
    let mut slot=SUPERVISOR.lock().map_err(|_|())?;
    let path=root.join("resident-life.sqlite3");
    if slot.as_ref().is_some_and(|s|s.root!=root){return Err(());}
    match op{
        0=>{
            if slot.is_some(){return Err(());}
            let mut ledger=Ledger::open(&path).map_err(|_|())?;
            ledger.reconcile_interrupted().map_err(|_|())?;
            let cycle=ledger.tick().map_err(|_|())?;
            let s=Supervisor{root:root.to_path_buf(),ledger,planner:Planner::default()};
            *slot=Some(s);
            Ok(cycle)
        }
        1=>{
            let s=slot.as_mut().ok_or(())?;
            s.ledger.tick().map_err(|_|())?;
            let sample=if now>=0&&ram>=0&&(0..=6).contains(&thermal)&&(0..=100).contains(&battery)&&(0..=1).contains(&plugged)&&(0..=1).contains(&low){
                Some(Sample{sampled_at_ms:now as u64,available_mib:ram as u64,thermal:thermal as u8,battery_percent:battery as u8,power:if plugged==1{Power::External}else{Power::Battery},low_memory:low==1})
            }else{None};
            let residency=match resident{0=>Residency::Empty,1=>Residency::Idle{model:Model::Qwen,backend:Backend::Cpu,idle_since_ms:now.max(0) as u64},_=>Residency::Unknown};
            let plan=s.planner.plan(now.max(0) as u64,sample,residency,None,Inventory::default(),true,false);
            // Only Hold permits an idle cache to remain. No model is loaded
            // by this observer, and a busy native engine cannot be cancelled.
            Ok(i64::from(plan!=Plan::Hold))
        }
        2=>{
            let s=slot.as_mut().ok_or(())?;
            s.ledger.stop().map_err(|_|())?;
            *slot=None;Ok(0)
        }
        3|4|5=>{
            // During a live service read its own Ledger, otherwise inspect
            // persisted state with a read-compatible new connection.
            let tmp;
            let ledger=if let Some(s)=slot.as_ref(){&s.ledger}else{tmp=Ledger::open(&path).map_err(|_|())?;&tmp};
            let (health,cycle)=ledger.inspect().map_err(|_|())?;
            Ok(match op{3=>cycle,4=>ledger.interruption_count().map_err(|_|())?,_=>match health{Health::Missing=>0,Health::Stopped=>1,Health::Interrupted=>2,Health::Fresh=>3,Health::Stale=>4,Health::Unverified=>5,Health::ResourceLimited=>6}})
        }
        _=>Err(()),
    }
}
/// Test-only native supervisor boundary. Caller owns the private root bytes.
#[no_mangle]
pub unsafe extern "C" fn triade_cognitive_pulse(root:*const u8,len:usize,op:i32,now:i64,ram:i64,thermal:i32,battery:i32,plugged:i32,low:i32,resident:i32)->i64{
    if root.is_null()||len==0||len>1024{return -2;}
    catch_unwind(AssertUnwindSafe(||{
        let Ok(s)=std::str::from_utf8(unsafe{std::slice::from_raw_parts(root,len)}) else{return -2;};
        if s.contains('\0'){return -2;}
        pulse(Path::new(s),op,now,ram,thermal,battery,plugged,low,resident).unwrap_or(-3)
    })).unwrap_or(-4)
}
