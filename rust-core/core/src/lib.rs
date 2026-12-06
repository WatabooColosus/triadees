#![forbid(unsafe_code)]
//! R1: portable contracts and bounded admission, not the Full runtime.

pub mod adaptive;
pub mod adaptive_qualia;
pub mod capability;
pub mod context;
pub mod crystal;
pub mod creator;
pub mod education;
pub mod engine_evidence;
pub mod engine_learning;
pub mod diagnostic_receipt;
pub mod diagnostic_wire;
pub mod engine_observation;
pub mod experience_ontology;
pub mod governance;
pub mod governor;
pub mod hypothalamus;
pub mod hybrid;
pub mod lease;
pub mod model_router;
pub mod npu_contract;
pub mod ontology;
pub mod ontology_qualia;
pub mod packet;
pub mod qualia;
pub mod semantic;
pub mod task;
pub mod trainer;

pub const CONTRACT_VERSION: i32 = 1;

/// Synthetic smoke test; no device measurement or production authorization.
pub fn self_test() -> bool {
    use governor::{admit, Decision, Resources, Work};
    let reading = Resources {
        available_mib: 2048,
        thermal: 0,
    };
    admit(Some(reading), Work::Maintenance, true) == Decision::Allowed
        && admit(None, Work::Maintenance, true) == Decision::MissingTelemetry
        && admit(Some(reading), Work::Inference, false) == Decision::Unauthorized
}
