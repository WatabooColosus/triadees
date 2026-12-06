//! Typed translation of diagnostic JNI metrics to laboratory observations.
//! No Binder authentication, I/O, physical attestation or routing authority.
use crate::engine_evidence::{Context, Engine, Environment};
use crate::engine_observation::{Exit, Failure, LabCollector, Observation};

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Backend {
    Cpu,
    VulkanSafe12,
}
pub struct DiagnosticBatch {
    backend: Backend,
    collector: LabCollector,
}

impl DiagnosticBatch {
    pub fn new(backend: Backend, reported_device: String) -> Self {
        let context = Context {
            environment: Environment::SoftwareLab,
            device: reported_device,
            engine_revision: "8b8de44c287ae2390adbb7a6d7e251f514602c43".into(),
            model_sha256: "74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db".into(),
            suite_revision: "four-v2".into(),
            workload: "isolated-generation".into(),
            context_tokens: 1024,
        };
        let (engine, profile) = match backend {
            Backend::Cpu => (Engine::Cpu, "cpu"),
            Backend::VulkanSafe12 => (Engine::VulkanSystem, "safe-12"),
        };
        Self {
            backend,
            collector: LabCollector::new(context, engine, "unattested".into(), profile.into()),
        }
    }

    /// Only for a completed worker response correlated by a future trusted
    /// caller. Admission denial must not be passed as an inference trial.
    /// Malformed metrics produce a retained incorrect trial, not a retry.
    pub fn completed(
        &mut self, case: u8, repetition: u8, metrics: &[i64],
        output: &[u8], monitor_samples: u32,
    ) -> Result<(), Failure> {
        let common = metrics.len() >= 6 && metrics[0] == 0
            && (1..=512).contains(&metrics[1])
            && (1..=16).contains(&metrics[2])
            && (1..=180_000).contains(&metrics[3])
            && (1..=65_536 * 1024).contains(&metrics[4])
            && monitor_samples > 0;
        let valid = common && match self.backend {
            Backend::Cpu => metrics.len() == 6 && metrics[5] == 0,
            Backend::VulkanSafe12 => metrics.len() == 9 && metrics[5] == 12
                && (1..=12).contains(&metrics[6])
                && (metrics[6]..=4096).contains(&metrics[7])
                && (1..=65_536_i64 * 1024 * 1024).contains(&metrics[8]),
        };
        self.collector.observe(Observation {
            case, repetition, exit: Exit::Completed,
            output: if valid { output } else { &[] },
            elapsed_ms: if valid { metrics[3] as u64 } else { 0 },
            peak_rss_kib: if valid { metrics[4] as u64 } else { 0 },
            offloaded_layers: if valid && self.backend == Backend::VulkanSafe12 {
                metrics[6] as u32
            } else { 0 },
            accelerator_buffer_bytes: if valid && self.backend == Backend::VulkanSafe12 {
                metrics[8] as u64
            } else { 0 },
        })
    }

    /// Only after a dispatched trial ends without a usable receipt.
    pub fn worker_lost(&mut self, case: u8, repetition: u8, timeout: bool) -> Result<(), Failure> {
        self.collector.observe(Observation {
            case, repetition, exit: if timeout { Exit::Timeout } else { Exit::Crash },
            output: &[], elapsed_ms: 0, peak_rss_kib: 0,
            offloaded_layers: 0, accelerator_buffer_bytes: 0,
        })
    }

    pub fn into_collector(self) -> LabCollector {
        self.collector
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::engine_evidence::{inference_batch_complete, Outcome};
    #[test]
    fn full_gpu_receipts_are_lab_only() {
        let mut batch = DiagnosticBatch::new(Backend::VulkanSafe12, "fixture".into());
        let metrics = [0, 12, 1, 700, 512000, 12, 12, 25, 1048576];
        let answers: [&[u8]; 4] = [b"blue", b"4", b"a", "cálido".as_bytes()];
        for case in 0..4 {
            for rep in 0..3 {
                batch.completed(case, rep, &metrics, answers[case as usize], 1).unwrap();
            }
        }
        let receipt = batch.into_collector().finish(10).unwrap();
        assert!(inference_batch_complete(&receipt));
        assert_eq!(receipt.key.context.environment, Environment::SoftwareLab);
    }
    #[test]
    fn malformed_and_false_offload_stop_batch() {
        for metrics in [
            vec![], vec![0, 12, 1, 700, 512000, 12, 13, 25, 1048576],
            vec![0, 12, 1, 700, 512000, 12, 12, 25, 0],
            vec![0, 12, 1, 700, -1, 12, 12, 25, 1048576],
        ] {
            let mut batch = DiagnosticBatch::new(Backend::VulkanSafe12, "fixture".into());
            batch.completed(0, 0, &metrics, b"blue", 1).unwrap();
            assert_eq!(batch.worker_lost(0, 1, false), Err(Failure::AlreadyStopped));
            assert_eq!(batch.into_collector().finish(10).unwrap().trials[0].outcome, Outcome::Incorrect);
        }
    }
    #[test]
    fn monitor_and_semantics_are_required() {
        let m = [0, 12, 1, 700, 512000, 0];
        for (samples, output) in [(0, b"blue".as_slice()), (1, b"red".as_slice())] {
            let mut batch = DiagnosticBatch::new(Backend::Cpu, "fixture".into());
            batch.completed(0, 0, &m, output, samples).unwrap();
            assert_eq!(batch.into_collector().finish(10).unwrap().trials[0].outcome, Outcome::Incorrect);
        }
    }
    #[test]
    fn lost_worker_is_retained() {
        let mut batch = DiagnosticBatch::new(Backend::Cpu, "fixture".into());
        batch.worker_lost(0, 0, true).unwrap();
        assert_eq!(batch.into_collector().finish(10).unwrap().trials[0].outcome, Outcome::Timeout);
    }
}
