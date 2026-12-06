//! Bounded experimental motor learning, separate from ontology truth and routing.
//! References and receipts must come from Central's scoped journal.
use crate::engine_evidence::{inference_batch_complete, Batch, Engine, Environment, Key};

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Error { Incomparable, Incomplete, ReusedEvidence, NotLater }
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Verdict { SupportedExperimental, RejectedRegression, RejectedNoGain }

#[derive(Clone, Debug)]
pub struct Hypothesis {
    cpu: Key,
    candidate: Key,
    discovery_refs: [String; 2],
    discovery_end: u64,
}
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Assessment {
    pub verdict: Verdict,
    pub latency_gain_basis_points: [i64; 4],
    pub cpu_peak_mib: u64,
    pub candidate_peak_mib: u64,
}
fn compare(cpu: &Batch, candidate: &Batch) -> Result<Assessment, Error> {
    if cpu.key.context != candidate.key.context
        || cpu.key.context.environment != Environment::SoftwareLab
        || cpu.key.engine != Engine::Cpu || candidate.key.engine != Engine::VulkanSystem
        || cpu.key.profile != "cpu" || candidate.key.profile != "safe-12" {
        return Err(Error::Incomparable);
    }
    if !inference_batch_complete(cpu) || !inference_batch_complete(candidate) {
        return Err(Error::Incomplete);
    }
    let median = |b: &Batch, case: u8| {
        let mut times = [0; 3];
        for t in b.trials.iter().filter(|t| t.case == case) {
            times[t.repetition as usize] = t.elapsed_ms;
        }
        times.sort_unstable();
        times[1]
    };
    let mut gains = [0; 4];
    let mut regression = false;
    let mut all_gain = true;
    for case in 0..4 {
        let a = median(cpu, case) as i64;
        let b = median(candidate, case) as i64;
        gains[case as usize] = (a-b)*10000/a;
        regression |= b > a;
        all_gain &= b*100 <= a*85;
    }
    let cpu_peak = cpu.trials.iter().map(|t| t.peak_rss_mib).max().unwrap_or(0);
    let gpu_peak = candidate.trials.iter().map(|t| t.peak_rss_mib).max().unwrap_or(0);
    // Conservative provisional policy: no increase in process RSS.
    // RSS excludes some accelerator memory; this is NOT physical safety.
    regression |= gpu_peak > cpu_peak;
    Ok(Assessment {
        verdict: if regression { Verdict::RejectedRegression }
            else if !all_gain { Verdict::RejectedNoGain }
            else { Verdict::SupportedExperimental },
        latency_gain_basis_points: gains,
        cpu_peak_mib: cpu_peak,
        candidate_peak_mib: gpu_peak,
    })
}

/// Creator: only propose a hypothesis after a comparable discovery pair.
pub fn propose(cpu_ref: &str, cpu: &Batch, gpu_ref: &str, gpu: &Batch)
    -> Result<Option<Hypothesis>, Error> {
    if cpu_ref.is_empty() || gpu_ref.is_empty() || cpu_ref == gpu_ref {
        return Err(Error::ReusedEvidence);
    }
    if compare(cpu,gpu)?.verdict != Verdict::SupportedExperimental { return Ok(None); }
    Ok(Some(Hypothesis {
        cpu: cpu.key.clone(), candidate: gpu.key.clone(),
        discovery_refs: [cpu_ref.into(),gpu_ref.into()],
        discovery_end: cpu.observed_at_ms.max(gpu.observed_at_ms),
    }))
}

/// Trainer: a distinct later pair, exact same keys. No self-review,
/// promotion, execution or persistent configuration changes.
pub fn assess(h: &Hypothesis, cpu_ref: &str, cpu: &Batch, gpu_ref: &str, gpu: &Batch)
    -> Result<Assessment, Error> {
    if cpu_ref.is_empty() || gpu_ref.is_empty() || cpu_ref == gpu_ref
        || h.discovery_refs.iter().any(|r| r == cpu_ref || r == gpu_ref) {
        return Err(Error::ReusedEvidence);
    }
    if cpu.key != h.cpu || gpu.key != h.candidate { return Err(Error::Incomparable); }
    if cpu.observed_at_ms <= h.discovery_end || gpu.observed_at_ms <= h.discovery_end {
        return Err(Error::NotLater);
    }
    compare(cpu,gpu)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::engine_evidence::{Context, Outcome, Stage, Trial};
    fn batch(engine: Engine, ms: u64, time: u64) -> Batch {
        Batch {
            key: Key {
                context: Context { environment: Environment::SoftwareLab, device:"fixture".into(),
                    engine_revision:"a".repeat(40), model_sha256:"b".repeat(64),
                    suite_revision:"four-v2".into(), workload:"isolated-generation".into(), context_tokens:1024 },
                engine, driver:"unattested".into(),
                profile: if engine==Engine::Cpu {"cpu"} else {"safe-12"}.into(),
            },
            stage: Stage::Inference, observed_at_ms:time,
            trials:(0..12).map(|i| Trial{case:i/3,repetition:i%3,outcome:Outcome::Correct,
                elapsed_ms:ms,peak_rss_mib:512,offload_observed:engine!=Engine::Cpu}).collect(),
        }
    }
    #[test]
    fn distinct_later_confirmation_and_regression() {
        let c=batch(Engine::Cpu,1000,1); let g=batch(Engine::VulkanSystem,700,2);
        let h=propose("c1",&c,"g1",&g).unwrap().unwrap();
        let c2=batch(Engine::Cpu,1000,3); let mut g2=batch(Engine::VulkanSystem,800,4);
        assert_eq!(assess(&h,"c2",&c2,"g2",&g2).unwrap().verdict,Verdict::SupportedExperimental);
        assert_eq!(assess(&h,"c1",&c2,"g2",&g2),Err(Error::ReusedEvidence));
        assert_eq!(assess(&h,"c2",&c,"g2",&g2),Err(Error::NotLater));
        for t in g2.trials.iter_mut().filter(|t|t.case==3) {t.elapsed_ms=1100;}
        assert_eq!(assess(&h,"c2",&c2,"g2",&g2).unwrap().verdict,Verdict::RejectedRegression);
        g2.trials[0].outcome=Outcome::Timeout;
        assert_eq!(assess(&h,"c2",&c2,"g2",&g2),Err(Error::Incomplete));
    }
    #[test]
    fn no_gain_memory_and_identity() {
        let c=batch(Engine::Cpu,1000,1);
        let mut g=batch(Engine::VulkanSystem,900,2);
        assert!(propose("c",&c,"g",&g).unwrap().is_none());
        for t in &mut g.trials {t.elapsed_ms=700;t.peak_rss_mib=513;}
        assert!(propose("c",&c,"g",&g).unwrap().is_none());
        g.key.context.device="different".into();
        assert!(matches!(propose("c",&c,"g",&g),Err(Error::Incomparable)));
    }
}
