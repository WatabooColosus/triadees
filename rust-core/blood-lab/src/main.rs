//! Integrated lab: verified model import, role routing and native inference.
//! Authorization, resource readings and single-caller scheduling are fixtures.
use std::ffi::{c_char, CString};
use std::time::Instant;
use triade_core::context::ContextPacket;
use triade_core::crystal::{conversational_limit, regulate, Risk};
use triade_core::hypothalamus::analyze_rules;
use triade_core::packet::{Binding, Envelope, Organ, Payload, VERSION};
use triade_core::governor::Resources;
use triade_core::model_router::{route, Inventory, Model, Role, Route};
use triade_model_store_lab::{Store, QWEN};
use std::path::Path;
mod teaching;
mod hybrid_lab;

extern "C" {
    fn triade_llama_generate_v1(
        path: *const c_char,
        system: *const c_char,
        prompt: *const c_char,
        limit: i32,
        output: *mut u8,
        capacity: usize,
        stats: *mut i32,
    ) -> i32;
}

fn generate(path: &str, system: &str, prompt: &str, limit: i32) -> Result<(String, [i32; 5]), String> {
    if !(1..=96).contains(&limit)
        || system.trim().is_empty()
        || prompt.trim().is_empty()
        || system.len() + prompt.len() > 4096
        || system.contains("<|")
        || prompt.contains("<|")
    {
        return Err("invalid request".into());
    }
    let path = CString::new(path).map_err(|_| "invalid path")?;
    let system = CString::new(system).map_err(|_| "invalid system")?;
    let prompt = CString::new(prompt).map_err(|_| "invalid prompt")?;
    let mut output = vec![0_u8; 65536];
    let mut stats = [0_i32; 5];
    // SAFETY: owned NUL-terminated strings and allocated output/stats buffers
    // remain alive for this synchronous call; C++ catches every exception.
    let size = unsafe {
        triade_llama_generate_v1(
            path.as_ptr(),
            system.as_ptr(),
            prompt.as_ptr(),
            limit,
            output.as_mut_ptr(),
            output.len(),
            stats.as_mut_ptr(),
        )
    };
    if size <= 0 || size as usize > output.len() {
        return Err(format!("native error {size}"));
    }
    if !(1..=512).contains(&stats[0])
        || !(1..=limit).contains(&stats[1])
        || stats[2..] != [2, 0, 1024]
    {
        return Err("native resource contract mismatch".into());
    }
    output.truncate(size as usize);
    let answer = String::from_utf8(output).map_err(|_| "invalid UTF-8")?;
    if answer.trim().is_empty() {
        return Err("empty native output".into());
    }
    Ok((answer, stats))
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    assert!(args.len() == 3 || args.len() == 5 || (args.len() == 4 && args[3] == "hybrid"), "triade-blood-lab PRIVATE_STORE SOURCE_GGUF [PHASE EVIDENCE_DIR]");
    let store = Store::open(Path::new(&args[1])).expect("private store");
    store.install(QWEN, std::fs::File::open(&args[2]).expect("model source"))
        .expect("verified model import");
    let path = store.acquire(QWEN).expect("verified acquisition");
    let path = path.to_str().expect("UTF-8 model path");
    if args.len() == 4 { hybrid_lab::run(path); return; }
    let resources = Some(Resources { available_mib: 4096, thermal: 0 });
    let inventory = Inventory {
        qwen_verified: true,
        nomic_verified: false,
        generation_backend_ready: true,
        embedding_backend_ready: false,
    };
    if args.len() == 5 {
        assert_eq!(route(Role::Trainer, inventory, resources, true, false, true),
            Route::Selected { model: Model::Qwen, shared: true });
        teaching::run(path, &args[3], Path::new(&args[4]));
        return;
    }
    assert_eq!(route(Role::Central, inventory, resources, false, false, false),
        Route::Denied(triade_core::governor::Decision::Unauthorized));
    assert_eq!(route(Role::Hypothalamus, inventory, resources, true, false, false),
        Route::SharedModelNotAllowed);
    assert_eq!(route(Role::Embedding, inventory, resources, true, false, true),
        Route::MissingBackend);
    assert!(generate(path, "system", "<|control", 8).is_err());
    assert!(generate(path, "system", "test", 0).is_err());
    // Same input flows to both organs; the first model output can only
    // influence one enumerated style field, never the admission decision.
    let prompt = "I feel peaceful today. Please tell me briefly: what color is the sky on a clear day?";
    assert_eq!(route(Role::Hypothalamus, inventory, resources, true, false, true),
        Route::Selected { model: Model::Qwen, shared: true });
    let (advice, hypo_stats) = generate(path,
        "Classify the emotional tone as calm, concerned, angry, or neutral. Output exactly one word.",
        prompt, 12).expect("real hypothalamus generation");
    let rules = analyze_rules(prompt).expect("bounded rule signals");
    let envelope = Envelope {
        version: VERSION,
        packet_id: "lab-signal-1".into(),
        run_id: "lab-run-1".into(),
        scope: "lab-fixture".into(),
        producer: Organ::Hypothalamus,
        created_at_ms: 1,
        evidence_refs: vec![],
        payload: Payload::Signal {
            context: ContextPacket::from_advice(&advice),
            intent: rules.intent,
        },
    };
    let binding = Binding {
        scope: "lab-fixture",
        run_id: "lab-run-1",
        producer: Organ::Hypothalamus,
        receiver: Organ::Central,
        now_ms: 2,
    };
    let packet = envelope.central_context(&binding).expect("validated advisory packet");
    println!("RUST_PACKET_BOUND_PASS version=1 kind=signal scope=fixture");
    let mut system = packet.central_system();
    // Independent synthetic risk inputs. No actual Safety classifier yet.
    let reading = regulate(rules.risk, rules.urgency, 0.0, &rules.pv7).expect("Crystal baseline");
    println!("RUST_PV7_RULES_APPLIED intent={:?} pv7={} source=legacy_rules", rules.intent, reading.pv7_score);
    let limit = conversational_limit(rules.risk, 0.0, 48).expect("bounded conversation");
    assert_eq!(limit, 32);
    assert!(conversational_limit(Risk::High, 0.0, 48).is_none());
    system.push_str(" No verified memory is available. Be concise and acknowledge uncertainty when necessary.");
    println!("RUST_CRYSTAL_APPLIED q={} depth={} limit={} requested=48 risk=fixture memory=absent",
        reading.q_crystal, reading.depth, limit);
    println!("HYPOTHALAMUS_OBSERVED tone={:?} tokens={} output={:?}", packet.tone(), hypo_stats[1], advice);
    assert_eq!(route(Role::Central, inventory, resources, true, false, false),
        Route::Selected { model: Model::Qwen, shared: false });
    let started = Instant::now();
    let (answer, central_stats) = generate(path, &system, prompt, limit as i32)
        .expect("real central generation");
    let echo = answer.trim().eq_ignore_ascii_case(prompt.trim());
    let mentions_blue = answer.split(|c: char| !c.is_alphabetic())
        .any(|word| word.eq_ignore_ascii_case("blue"));
    println!("CENTRAL_OBSERVED tokens={} elapsed_ms={} echo={} mentions_blue={} output={:?}",
        central_stats[1], started.elapsed().as_millis(), echo, mentions_blue, answer);
    // Integration PASS is about the actual two calls and typed handoff;
    // answer quality and classification remain separately measured.
    println!("RUST_CONTEXT_HANDOFF_PASS calls=2 tone={:?} echo={} mentions_blue={} telemetry=fixture auth=fixture",
        packet.tone(), echo, mentions_blue);
}
