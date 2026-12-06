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
/// Per-case evidence from the same trusted task runner, not attestation.
/// Case indices are canonical contiguous IDs from the pinned suite.
#[derive(Clone, Copy, Debug)]
pub struct CaseObservation {
    pub case_id: u32,
    pub elapsed_ms: u64,
    pub output_matched: bool,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum CaseDenial { Aggregate(Denial), InvalidCases, Regression, Telemetry }

/// A stricter advisory gate. Require fresh telemetry, external power and
/// independent governor authorization; every paired case must gain >=15%.
/// Does not change the old aggregate API or enable device execution.
pub fn assess_cases(
    cpu: &Observation, npu: &Observation,
    cpu_cases: &[CaseObservation], npu_cases: &[CaseObservation],
    sample: crate::adaptive::Sample, now: u64, authorized: bool, busy: bool,
) -> Result<Advice, CaseDenial> {
    use crate::adaptive::Power;
    if !authorized || busy || sample.sampled_at_ms > now
        || now - sample.sampled_at_ms > 5000 || sample.low_memory
        || sample.thermal > 1 || sample.battery_percent > 100
        || sample.power != Power::External {
        return Err(CaseDenial::Telemetry);
    }
    let advice = assess(cpu, npu, sample.available_mib).map_err(CaseDenial::Aggregate)?;
    let count = cpu.cases as usize;
    if cpu_cases.len() != count || npu_cases.len() != count {
        return Err(CaseDenial::InvalidCases);
    }
    let mut cpu_times = Vec::with_capacity(count);
    let mut npu_times = Vec::with_capacity(count);
    let mut regression = false;
    for (i, (c, n)) in cpu_cases.iter().zip(npu_cases).enumerate() {
        if c.case_id != i as u32 || n.case_id != i as u32
            || !c.output_matched || !n.output_matched
            || !(1..=180_000).contains(&c.elapsed_ms)
            || !(1..=180_000).contains(&n.elapsed_ms) {
            return Err(CaseDenial::InvalidCases);
        }
        regression |= n.elapsed_ms * 100 > c.elapsed_ms * 85;
        cpu_times.push(c.elapsed_ms);
        npu_times.push(n.elapsed_ms);
    }
    let median = |v: &mut Vec<u64>| {
        v.sort_unstable();
        (v[(v.len()-1)/2] + v[v.len()/2])/2
    };
    if median(&mut cpu_times) != cpu.median_ms || median(&mut npu_times) != npu.median_ms {
        return Err(CaseDenial::InvalidCases);
    }
    if regression { return Err(CaseDenial::Regression); }
    Ok(advice)
}

#[cfg(test)]
mod case_tests {
    use super::*;
    use crate::adaptive::{Power, Sample};
    fn fixture() -> (Observation, Observation, Vec<CaseObservation>, Vec<CaseObservation>, Sample) {
        let identity = Identity { device:"fixture".into(), soc:"fixture-soc".into(),
            runtime_sha256:"a".repeat(64), model_sha256:"b".repeat(64), suite_sha256:"c".repeat(64),
            format:Format::Tflite, task:Task::Embedding };
        let cpu = Observation { identity, backend:Backend::Cpu, physical:true,
            delegated_ops:0, total_ops:4, fallback_observed:false, cases:12,
            matched_cases:12, median_ms:100, peak_rss_mib:500 };
        let npu = Observation { backend:Backend::QualcommHtp, delegated_ops:4,
            median_ms:80, ..cpu.clone() };
        let cases = |ms| (0..12).map(|i| CaseObservation { case_id:i, elapsed_ms:ms,
            output_matched:true }).collect();
        let sample = Sample { sampled_at_ms:100, available_mib:4096, thermal:0,
            battery_percent:80, power:Power::External, low_memory:false };
        (cpu,npu,cases(100),cases(80),sample)
    }
    #[test]
    fn median_cannot_hide_single_case_regression() {
        let (c,n,cs,mut ns,s)=fixture();
        assert!(assess_cases(&c,&n,&cs,&ns,s,100,true,false).is_ok());
        ns[11].elapsed_ms=101;
        assert_eq!(assess_cases(&c,&n,&cs,&ns,s,100,true,false),Err(CaseDenial::Regression));
        ns[11].elapsed_ms=85;
        assert!(assess_cases(&c,&n,&cs,&ns,s,100,true,false).is_ok());
    }
    #[test]
    fn rejects_duplicate_missing_quality_and_forged_median() {
        let (c,mut n,cs,mut ns,s)=fixture();
        ns[11].case_id=0;
        assert_eq!(assess_cases(&c,&n,&cs,&ns,s,100,true,false),Err(CaseDenial::InvalidCases));
        ns[11].case_id=11; ns[11].output_matched=false;
        assert_eq!(assess_cases(&c,&n,&cs,&ns,s,100,true,false),Err(CaseDenial::InvalidCases));
        ns[11].output_matched=true;
        assert_eq!(assess_cases(&c,&n,&cs,&ns[..11],s,100,true,false),Err(CaseDenial::InvalidCases));
        n.median_ms=70;
        assert_eq!(assess_cases(&c,&n,&cs,&ns,s,100,true,false),Err(CaseDenial::InvalidCases));
    }
    #[test]
    fn rejects_stale_battery_busy_and_unauthorized() {
        let (c,n,cs,ns,s)=fixture();
        for (reading, now, authorized, busy) in [
            (s, 5101, true, false), (s, 99, true, false),
            (Sample{power:Power::Battery,..s},100,true,false),
            (Sample{thermal:2,..s},100,true,false),
            (s,100,false,false), (s,100,true,true),
        ] {
            assert_eq!(assess_cases(&c,&n,&cs,&ns,reading,now,authorized,busy),Err(CaseDenial::Telemetry));
        }
    }
}
