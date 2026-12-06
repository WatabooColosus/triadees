//! Minimal JNI boundary. No Java object access, data writes or execution rights.

use std::ffi::c_void;

#[no_mangle]
pub extern "system" fn Java_co_wataboo_triade_rustcore_NativeCore_contractVersion(
    _env: *mut c_void,
    _class: *mut c_void,
) -> i32 {
    triade_core::CONTRACT_VERSION
}

#[no_mangle]
pub extern "system" fn Java_co_wataboo_triade_rustcore_NativeCore_selfTest(
    _env: *mut c_void,
    _class: *mut c_void,
) -> i32 {
    i32::from(triade_core::self_test())
}

/// Read-only policy evaluation. Negative fields mean unavailable; no work is executed.
#[no_mangle]
pub extern "system" fn Java_co_wataboo_triade_rustcore_NativeCore_evaluateResources(
    _env: *mut c_void,
    _class: *mut c_void,
    available_mib: i64,
    thermal: i32,
    workload: i32,
    authorized: u8,
) -> i32 {
    use triade_core::governor::{admit, Decision, Resources, Work};
    let work = match workload {
        0 => Work::Maintenance,
        1 => Work::Inference,
        2 => Work::Formation,
        _ => return 3,
    };
    if authorized == 0 {
        return 1;
    }
    if thermal > 6 || thermal < -1 || available_mib < -1 {
        return 3;
    }
    let reading = if thermal == -1 || available_mib == -1 {
        None
    } else {
        Some(Resources {
            available_mib: available_mib as u64,
            thermal: thermal as u8,
        })
    };
    match admit(reading, work, true) {
        Decision::Allowed => 0,
        Decision::Unauthorized => 1,
        Decision::MissingTelemetry => 2,
        Decision::InvalidTelemetry => 3,
        Decision::ThermalLimit => 4,
        Decision::MemoryLimit => 5,
    }
}

/// One-shot diagnostic plan, not a durable authorization token.
/// Model and CPU evidence refer solely to the pinned laboratory Qwen/engine.
#[no_mangle]
pub extern "system" fn Java_co_wataboo_triade_rustcore_NativeCore_planBloodDiagnostic(
    _env: *mut c_void,
    _class: *mut c_void,
    now_ms: i64,
    sampled_ms: i64,
    available_mib: i64,
    thermal: i32,
    battery: i32,
    plugged: i32,
    low_memory: u8,
    model_verified: u8,
    authorized: u8,
) -> i32 {
    use triade_core::adaptive::{Backend, BackendEvidence, Demand, Plan, Planner, Power, Residency, Sample};
    use triade_core::model_router::{Inventory, Model, Role};
    if authorized != 1 || model_verified != 1 {
        return 1;
    }
    if now_ms < 0 || sampled_ms < 0 || available_mib < 0 || !(0..=6).contains(&thermal)
        || !(0..=100).contains(&battery) || !(0..=1).contains(&plugged) {
        return 2;
    }
    let sample = Sample {
        sampled_at_ms: sampled_ms as u64,
        available_mib: available_mib as u64,
        thermal: thermal as u8,
        battery_percent: battery as u8,
        power: if plugged == 1 { Power::External } else { Power::Battery },
        low_memory: low_memory != 0,
    };
    let demand = Demand {
        role: Role::Central,
        model_peak_extra_mib: 1024,
        backends: BackendEvidence { cpu_inference_verified: true, ..Default::default() },
    };
    let inventory = Inventory {
        qwen_verified: true,
        generation_backend_ready: true,
        ..Default::default()
    };
    match Planner::default().plan(now_ms as u64, Some(sample), Residency::Empty,
        Some(demand), inventory, true, false) {
        Plan::Load { model: Model::Qwen, backend: Backend::Cpu } => 0,
        _ => 3,
    }
}

/// Execute actual ontology and Qualia algorithms on a fresh synthetic graph.
 /// No personal data, persistence, model calls, or authority is exposed.
fn ontology_probe() -> Result<i32, triade_core::ontology::Error> {
    use triade_core::ontology::{Answer, Error, Matrix, Polarity, Relation, Triple};
    use triade_core::ontology_qualia::{Action, Qualia};
    let scope = "android-fixture";
    let mut m = Matrix::new(scope)?;
    for id in ["instance", "subtype", "category", "unknown"] {
        m.concept(scope, id, id)?;
    }
    let t = |a: &str, relation, b: &str| Triple {
        subject: a.into(), relation, object: b.into(),
    };
    let first = t("instance", Relation::InstanceOf, "subtype");
    let second = t("subtype", Relation::IsA, "category");
    let wanted = t("instance", Relation::InstanceOf, "category");
    let mut mask = 0;
    m.propose(scope, "a", first, Polarity::Supports, "source:a")?;
    m.propose(scope, "b", second, Polarity::Supports, "source:b")?;
    if m.query(scope, &wanted)? == Answer::Unknown { mask |= 1; }
    m.review_from_trusted_adapter(scope, "a", "review:a")?;
    m.review_from_trusted_adapter(scope, "b", "review:b")?;
    if matches!(m.query(scope, &wanted)?, Answer::Supported(p) if p.len()==2 && p[0].claim_id=="a" && p[1].claim_id=="b") { mask |= 2; }
    m.propose(scope, "c", wanted.clone(), Polarity::Refutes, "source:c")?;
    m.review_from_trusted_adapter(scope, "c", "review:c")?;
    if m.query(scope, &wanted)? == Answer::Conflict { mask |= 4; }
    m.revoke(scope, "c")?;
    m.revoke(scope, "b")?;
    if m.query(scope, &wanted)? == Answer::Unknown { mask |= 8; }
    if m.query("other", &wanted) == Err(Error::WrongScope) { mask |= 16; }
    let mut q = Qualia::new(scope).map_err(|_| Error::Invalid)?;
    q.observe(scope, &m, &wanted, "obs:1").map_err(|_| Error::Invalid)?;
    let before = q.missions(scope, &m).map_err(|_| Error::Invalid)?;
    q.observe(scope, &m, &wanted, "obs:2").map_err(|_| Error::Invalid)?;
    let after = q.missions(scope, &m).map_err(|_| Error::Invalid)?;
    if before.is_empty() && after.len()==1 && after[0].action==Action::Research && after[0].observations==2 { mask |= 32; }
    Ok(mask)
}

#[no_mangle]
pub extern "system" fn Java_co_wataboo_triade_rustcore_NativeCore_ontologyDiagnostic(
    _env: *mut c_void, _class: *mut c_void,
) -> i32 {
    std::panic::catch_unwind(|| ontology_probe().unwrap_or(-1)).unwrap_or(-1)
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::ptr::null_mut;

    #[test]
    fn resource_abi_denies_unknown_and_invalid() {
        let evaluate = |memory, thermal, work, auth| {
            Java_co_wataboo_triade_rustcore_NativeCore_evaluateResources(
                null_mut(), null_mut(), memory, thermal, work, auth,
            )
        };
        assert_eq!(evaluate(4096, -1, 1, 1), 2);
        assert_eq!(evaluate(-1, 0, 1, 1), 2);
        assert_eq!(evaluate(4096, 7, 1, 1), 3);
        assert_eq!(evaluate(4096, 0, 99, 1), 3);
        assert_eq!(evaluate(4096, 0, 1, 0), 1);
        assert_eq!(evaluate(4096, 3, 1, 1), 4);
        assert_eq!(evaluate(1024, 0, 1, 1), 5);
        assert_eq!(evaluate(4096, 0, 1, 1), 0);
    }

    #[test]
    fn blood_gate_uses_real_policy_boundaries() {
        let eval = |now, sample, ram, thermal, battery, plugged, low, model, auth| {
            Java_co_wataboo_triade_rustcore_NativeCore_planBloodDiagnostic(
                null_mut(), null_mut(), now, sample, ram, thermal, battery, plugged, low, model, auth,
            )
        };
        assert_eq!(eval(100, 100, 4096, 0, 90, 1, 0, 1, 1), 0);
        assert_ne!(eval(100, 100, 4096, 0, 90, 1, 0, 1, 0), 0);
        assert_ne!(eval(100, 100, 4096, 0, 90, 1, 0, 0, 1), 0);
        assert_ne!(eval(6000, 0, 4096, 0, 90, 1, 0, 1, 1), 0);
        assert_ne!(eval(100, 100, 2559, 0, 90, 1, 0, 1, 1), 0);
        assert_ne!(eval(100, 100, 4096, 3, 90, 1, 0, 1, 1), 0);
        assert_ne!(eval(100, 100, 4096, 0, 15, 0, 0, 1, 1), 0);
        assert_ne!(eval(100, 100, 4096, 0, 90, 1, 1, 1, 1), 0);
    }

    #[test]
    fn ontology_abi_executes_six_real_fixture_checks() {
        assert_eq!(Java_co_wataboo_triade_rustcore_NativeCore_ontologyDiagnostic(null_mut(), null_mut()), 63);
    }

    #[test]
    fn scalar_abi_contract() {
        assert_eq!(
            Java_co_wataboo_triade_rustcore_NativeCore_contractVersion(null_mut(), null_mut()),
            1
        );
        assert_eq!(
            Java_co_wataboo_triade_rustcore_NativeCore_selfTest(null_mut(), null_mut()),
            1
        );
    }
}
