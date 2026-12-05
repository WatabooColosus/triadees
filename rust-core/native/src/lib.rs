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
