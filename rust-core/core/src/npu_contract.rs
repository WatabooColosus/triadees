//! Independent NPU task contract; no runtime activation or device attestation.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Format { Tflite, Gguf, Other }
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Task { Classification, Embedding }
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Backend { Cpu, QualcommHtp, Unknown }
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Denial { InvalidIdentity, Format, Scope, NotPhysical, Fallback, Quality, Resources, NoGain }
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Identity {
    pub device: String,
    pub soc: String,
    pub runtime_sha256: String,
    pub model_sha256: String,
    pub suite_sha256: String,
    pub format: Format,
    pub task: Task,
}
#[derive(Clone, Debug)]
pub struct Observation {
    pub identity: Identity,
    pub backend: Backend,
    pub physical: bool,
    // Trusted adapter evidence: full target graph delegation, not delegate creation.
    pub delegated_ops: u32,
    pub total_ops: u32,
    pub fallback_observed: bool,
    pub cases: u32,
    pub matched_cases: u32,
    pub median_ms: u64,
    pub peak_rss_mib: u64,
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Advice { pub median_ms: u64, pub peak_rss_mib: u64 }
fn label(s: &str) -> bool {
    !s.is_empty() && s.len() <= 128 && s.bytes().all(|b| b.is_ascii_alphanumeric() || b"._:-".contains(&b))
}
fn sha(s: &str) -> bool {
    s.len() == 64 && s.bytes().all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b))
}
/// Advice only. An independent governor still owns execution authorization.
/// Identical model, suite and device required; no GGUF-to-TFLite comparison.
pub fn assess(cpu: &Observation, npu: &Observation, available_mib: u64) -> Result<Advice, Denial> {
    let k = &cpu.identity;
    if !label(&k.device) || !label(&k.soc) || !sha(&k.runtime_sha256)
        || !sha(&k.model_sha256) || !sha(&k.suite_sha256) {
        return Err(Denial::InvalidIdentity);
    }
    if k.format != Format::Tflite || npu.identity.format != Format::Tflite {
        return Err(Denial::Format);
    }
    if k != &npu.identity || cpu.backend != Backend::Cpu || npu.backend != Backend::QualcommHtp {
        return Err(Denial::Scope);
    }
    if !cpu.physical || !npu.physical { return Err(Denial::NotPhysical); }
    if npu.fallback_observed || npu.total_ops == 0 || npu.delegated_ops != npu.total_ops
        || cpu.total_ops != npu.total_ops || cpu.delegated_ops != 0 || cpu.fallback_observed {
        return Err(Denial::Fallback);
    }
    if cpu.cases < 12 || cpu.cases > 1024 || npu.cases != cpu.cases
        || cpu.matched_cases != cpu.cases || npu.matched_cases != npu.cases {
        return Err(Denial::Quality);
    }
    for o in [cpu, npu] {
        if !(1..=180_000).contains(&o.median_ms) || !(1..=65_536).contains(&o.peak_rss_mib)
            || o.peak_rss_mib.checked_add(1536).map_or(true, |m| m > available_mib) {
            return Err(Denial::Resources);
        }
    }
    if npu.median_ms * 100 > cpu.median_ms * 85 { return Err(Denial::NoGain); }
    Ok(Advice { median_ms: npu.median_ms, peak_rss_mib: npu.peak_rss_mib })
}
#[cfg(test)]
mod tests {
    use super::*;
    fn pair() -> (Observation, Observation) {
        let cpu = Observation {
            identity: Identity { device:"fixture".into(), soc:"fixture-soc".into(),
                runtime_sha256:"a".repeat(64), model_sha256:"b".repeat(64), suite_sha256:"c".repeat(64),
                format:Format::Tflite, task:Task::Embedding },
            backend:Backend::Cpu, physical:true, delegated_ops:0, total_ops:4,
            fallback_observed:false, cases:12, matched_cases:12, median_ms:100, peak_rss_mib:500,
        };
        let npu = Observation { backend:Backend::QualcommHtp, delegated_ops:4, median_ms:85, ..cpu.clone() };
        (cpu,npu)
    }
    #[test]
    fn comparison_and_threshold() {
        let (cpu,mut npu)=pair();
        assert!(assess(&cpu,&npu,4096).is_ok());
        npu.median_ms=86;
        assert_eq!(assess(&cpu,&npu,4096),Err(Denial::NoGain));
    }
    #[test]
    fn no_fallback_or_synthetic_promotion() {
        let (cpu,mut npu)=pair();
        npu.physical=false;
        assert_eq!(assess(&cpu,&npu,4096),Err(Denial::NotPhysical));
        npu.physical=true; npu.delegated_ops=3;
        assert_eq!(assess(&cpu,&npu,4096),Err(Denial::Fallback));
        npu.delegated_ops=4; npu.fallback_observed=true;
        assert_eq!(assess(&cpu,&npu,4096),Err(Denial::Fallback));
    }
    #[test]
    fn model_format_identity_quality_and_memory() {
        let (cpu,mut npu)=pair();
        npu.identity.format=Format::Gguf;
        assert_eq!(assess(&cpu,&npu,4096),Err(Denial::Format));
        npu.identity=cpu.identity.clone(); npu.identity.model_sha256="d".repeat(64);
        assert_eq!(assess(&cpu,&npu,4096),Err(Denial::Scope));
        npu.identity=cpu.identity.clone(); npu.matched_cases=11;
        assert_eq!(assess(&cpu,&npu,4096),Err(Denial::Quality));
        npu.matched_cases=12;
        assert_eq!(assess(&cpu,&npu,2000),Err(Denial::Resources));
    }
}
