//! Provisional policy for R1. Inputs must come from a trusted platform adapter.

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Resources {
    pub available_mib: u64,
    /// Android thermal scale 0..=6. Unknown readings must be represented by None.
    pub thermal: u8,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Work {
    Maintenance,
    Inference,
    Formation,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Decision {
    Allowed,
    Unauthorized,
    MissingTelemetry,
    InvalidTelemetry,
    ThermalLimit,
    MemoryLimit,
}

/// Pure admission decision. Does not execute work or grant permissions.
pub fn admit(reading: Option<Resources>, work: Work, authorized: bool) -> Decision {
    if !authorized {
        return Decision::Unauthorized;
    }
    let Some(reading) = reading else {
        return Decision::MissingTelemetry;
    };
    if reading.thermal > 6 {
        return Decision::InvalidTelemetry;
    }
    if reading.thermal > 2 {
        return Decision::ThermalLimit;
    }
    let floor = match work {
        Work::Maintenance => 512,
        Work::Inference => 1536,
        Work::Formation => 2048,
    };
    if reading.available_mib < floor {
        return Decision::MemoryLimit;
    }
    Decision::Allowed
}

#[cfg(test)]
mod tests {
    use super::*;

    fn reading(available_mib: u64, thermal: u8) -> Option<Resources> {
        Some(Resources {
            available_mib,
            thermal,
        })
    }

    #[test]
    fn denied_without_authorization_or_reading() {
        for work in [Work::Maintenance, Work::Inference, Work::Formation] {
            assert_eq!(admit(reading(8192, 0), work, false), Decision::Unauthorized);
            assert_eq!(admit(None, work, true), Decision::MissingTelemetry);
        }
    }

    #[test]
    fn rejects_invalid_and_hot_measurements() {
        assert_eq!(
            admit(reading(8192, 7), Work::Inference, true),
            Decision::InvalidTelemetry
        );
        for thermal in 3..=6 {
            assert_eq!(
                admit(reading(8192, thermal), Work::Maintenance, true),
                Decision::ThermalLimit
            );
        }
    }

    #[test]
    fn resource_boundaries() {
        for (work, floor) in [
            (Work::Maintenance, 512),
            (Work::Inference, 1536),
            (Work::Formation, 2048),
        ] {
            assert_eq!(
                admit(reading(floor - 1, 0), work, true),
                Decision::MemoryLimit
            );
            assert_eq!(admit(reading(floor, 2), work, true), Decision::Allowed);
        }
    }
}
