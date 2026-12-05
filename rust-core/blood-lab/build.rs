fn main() {
    println!("cargo:rerun-if-env-changed=TRIADE_LLAMA_LIB_DIR");
    let dir = std::env::var("TRIADE_LLAMA_LIB_DIR").expect("native llama library directory");
    println!("cargo:rustc-link-search=native={dir}");
    println!("cargo:rustc-link-lib=dylib=triade_llama_bridge");
}
