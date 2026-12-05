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

#[cfg(test)]
mod tests {
    use super::*;
    use std::ptr::null_mut;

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
