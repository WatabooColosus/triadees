//! Isolated real inference. Model bytes verified by the CI harness, not
//! by this executable. No production authorization or model store yet.
use std::ffi::{c_char, CString};
use std::time::Instant;
use triade_core::governor::{admit, Decision, Resources, Work};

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
    assert_eq!(args.len(), 2, "triade-blood-lab VERIFIED_MODEL_PATH");
    // Synthetic admission inputs only; do not label this device telemetry.
    assert_eq!(
        admit(Some(Resources { available_mib: 2048, thermal: 0 }), Work::Inference, true),
        Decision::Allowed
    );
    assert!(generate(&args[1], "system", "<|control", 8).is_err());
    assert!(generate(&args[1], "system", "test", 0).is_err());
    assert!(generate("/nonexistent-triade-model", "system", "test", 8).is_err());
    let started = Instant::now();
    let (answer, stats) = generate(
        &args[1],
        "Answer briefly in English.",
        "Complete this sentence: The sky is",
        16,
    ).expect("real llama.cpp generation");
    println!("NATIVE_RESPONSE {:?}", answer);
    println!(
        "RUST_BLOOD_NATIVE_PASS prompt_tokens={} generated_tokens={} cpu_threads={} gpu_layers={} context={} elapsed_ms={} telemetry=fixture",
        stats[0], stats[1], stats[2], stats[3], stats[4], started.elapsed().as_millis()
    );
}
