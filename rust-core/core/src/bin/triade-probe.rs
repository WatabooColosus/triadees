fn main() {
    if !triade_core::self_test() {
        eprintln!("TRIADE_RUST_R1_FAIL");
        std::process::exit(1);
    }
    println!(
        "TRIADE_RUST_R1_PASS contract={} synthetic=true",
        triade_core::CONTRACT_VERSION
    );
}
