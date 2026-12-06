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
