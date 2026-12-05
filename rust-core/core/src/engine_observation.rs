//! Experimental bounded adapter for laboratory observations only.
//! External receipts cannot set PhysicalDevice; no JNI, I/O or attestation.
use crate::engine_evidence::{Batch, Context, Engine, Environment, Key, Outcome, Stage, Trial};
const MAX_OUTPUT: usize = 256;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Failure {
    InvalidSlot,
    DuplicateOrOutOfOrder,
    AlreadyStopped,
    Empty,
}
#[derive(Clone, Copy, Debug)]
pub enum Exit {
    Completed,
    Crash,
    Timeout,
    Unavailable,
}
pub struct Observation<'a> {
    pub case: u8,
    pub repetition: u8,
    pub exit: Exit,
    pub output: &'a [u8],
    pub elapsed_ms: u64,
    pub peak_rss_kib: u64,
    pub offloaded_layers: u32,
    pub accelerator_buffer_bytes: u64,
}
pub struct LabCollector {
    key: Key,
    trials: Vec<Trial>,
    stopped: bool,
}
fn correct(case: u8, output: &[u8]) -> bool {
    if output.len() > MAX_OUTPUT {
        return false;
    }
    let Ok(value) = std::str::from_utf8(output) else {
        return false;
    };
    let value = value.trim_matches([' ', '\r', '\n', '\t']);
    let value = value.trim_end_matches(['.', ' ', '\r', '\n', '\t']);
    let value = value.to_ascii_lowercase();
    match case {
        0 => value == "blue",
        1 => value == "4",
        2 => value == "a",
        3 => value == "caliente" || value == "cálido",
        _ => false,
    }
}
impl LabCollector {
    /// Explicitly downgrade any supplied physical label. Only an eventual
    /// trusted platform adapter may establish the actual environment.
    pub fn new(mut context: Context, engine: Engine, driver: String, profile: String) -> Self {
        context.environment = Environment::SoftwareLab;
        Self {
            key: Key { context, engine, driver, profile },
            trials: Vec::with_capacity(12),
            stopped: false,
        }
    }
    pub fn observe(&mut self, observation: Observation<'_>) -> Result<(), Failure> {
        if self.stopped || self.trials.len() == 12 {
            return Err(Failure::AlreadyStopped);
        }
        if observation.case >= 4 || observation.repetition >= 3 {
            return Err(Failure::InvalidSlot);
        }
        if usize::from(observation.case) * 3 + usize::from(observation.repetition)
            != self.trials.len()
        {
            return Err(Failure::DuplicateOrOutOfOrder);
        }
        let offload = observation.offloaded_layers > 0
            && observation.accelerator_buffer_bytes > 0;
        let cpu_clean = observation.offloaded_layers == 0
            && observation.accelerator_buffer_bytes == 0;
        let outcome = match observation.exit {
            Exit::Crash => Outcome::Crash,
            Exit::Timeout => Outcome::Timeout,
            Exit::Unavailable => Outcome::Unavailable,
            Exit::Completed => {
                let resources = (1..=180_000).contains(&observation.elapsed_ms)
                    && (1..=65_536 * 1024).contains(&observation.peak_rss_kib);
                let backend = if self.key.engine == Engine::Cpu { cpu_clean } else { offload };
                if resources && backend && correct(observation.case, observation.output) {
                    Outcome::Correct
                } else {
                    Outcome::Incorrect
                }
            }
        };
        self.trials.push(Trial {
            case: observation.case,
            repetition: observation.repetition,
            outcome,
            elapsed_ms: observation.elapsed_ms,
            peak_rss_mib: observation.peak_rss_kib.div_ceil(1024),
            offload_observed: offload,
        });
        if outcome != Outcome::Correct {
            self.stopped = true;
        }
        Ok(())
    }
    /// Preserves partial and failed batches. Does not mark them verified.
    pub fn finish(self, observed_at_ms: u64) -> Result<Batch, Failure> {
        if self.trials.is_empty() {
            return Err(Failure::Empty);
        }
        Ok(Batch {
            key: self.key,
            stage: Stage::Inference,
            observed_at_ms,
            trials: self.trials,
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::adaptive::{Power, Sample};
    use crate::engine_evidence::{inference_batch_complete, EvidenceRegistry, Reject};

    fn context() -> Context {
        Context {
            environment: Environment::PhysicalDevice,
            device: "fixture".into(),
            engine_revision: "a".repeat(40),
            model_sha256: "b".repeat(64),
            suite_revision: "four-v2".into(),
            workload: "generation".into(),
            context_tokens: 1024,
        }
    }
    fn collector(engine: Engine) -> LabCollector {
        LabCollector::new(context(), engine, "fixture".into(), "safe".into())
    }
    fn observation(case: u8, repetition: u8, gpu: bool) -> Observation<'static> {
        Observation {
            case,
            repetition,
            exit: Exit::Completed,
            output: [b"blue" as &[u8], b"4", b"A", "cálido".as_bytes()][case as usize],
            elapsed_ms: 100,
            peak_rss_kib: 1025,
            offloaded_layers: if gpu { 4 } else { 0 },
            accelerator_buffer_bytes: if gpu { 100 } else { 0 },
        }
    }
    #[test]
    fn complete_lab_is_never_physical_advice() {
        let mut collector = collector(Engine::VulkanSystem);
        for case in 0..4 {
            for rep in 0..3 {
                collector.observe(observation(case, rep, true)).unwrap();
            }
        }
        let batch = collector.finish(10).unwrap();
        assert!(inference_batch_complete(&batch));
        assert_eq!(batch.key.context.environment, Environment::SoftwareLab);
        assert_eq!(batch.trials[0].peak_rss_mib, 2);
        let key = batch.key.clone();
        let mut registry = EvidenceRegistry::default();
        registry.record(batch).unwrap();
        let sample = Sample { sampled_at_ms: 10, available_mib: 4096, thermal: 0,
            battery_percent: 90, power: Power::External, low_memory: false };
        assert_eq!(registry.recommend(&key.context, &[key.clone()], 10, sample, true, false),
            Err(Reject::NoBaseline));
    }
    #[test]
    fn failure_is_retained_and_stops_collection() {
        let mut c = collector(Engine::VulkanSystem);
        c.observe(observation(0, 0, false)).unwrap();
        assert_eq!(c.observe(observation(0, 1, true)), Err(Failure::AlreadyStopped));
        let batch = c.finish(10).unwrap();
        assert_eq!(batch.trials[0].outcome, Outcome::Incorrect);
        assert!(!inference_batch_complete(&batch));
    }
    #[test]
    fn slots_and_timeout_fail_closed() {
        let mut c = collector(Engine::Cpu);
        assert_eq!(c.observe(observation(0, 1, false)), Err(Failure::DuplicateOrOutOfOrder));
        c.observe(observation(0, 0, false)).unwrap();
        assert_eq!(c.observe(observation(0, 0, false)), Err(Failure::DuplicateOrOutOfOrder));
        let mut o = observation(0, 1, false);
        o.exit = Exit::Timeout;
        c.observe(o).unwrap();
        let batch = c.finish(10).unwrap();
        assert_eq!(batch.trials[1].outcome, Outcome::Timeout);
        assert!(!inference_batch_complete(&batch));
    }
    #[test]
    fn rejects_false_semantics_and_partial_offload() {
        let mut c = collector(Engine::Cpu);
        let mut o = observation(0, 0, false);
        o.output = b"red";
        c.observe(o).unwrap();
        assert_eq!(c.finish(10).unwrap().trials[0].outcome, Outcome::Incorrect);
        let mut c = collector(Engine::Cpu);
        let mut o = observation(0, 0, false);
        o.offloaded_layers = 1;
        c.observe(o).unwrap();
        assert_eq!(c.finish(10).unwrap().trials[0].outcome, Outcome::Incorrect);
    }
}
