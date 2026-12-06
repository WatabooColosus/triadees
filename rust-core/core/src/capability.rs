//! Versioned, compiled capabilities. No code generation or ambient authority.

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Capability {
    SumV1,
    CompareV1,
}

impl Capability {
    pub fn parse(id: &str) -> Option<Self> {
        match id {
            "arithmetic.sum.v1" => Some(Self::SumV1),
            "arithmetic.compare.v1" => Some(Self::CompareV1),
            _ => None,
        }
    }

    pub fn id(self) -> &'static str {
        match self {
            Self::SumV1 => "arithmetic.sum.v1",
            Self::CompareV1 => "arithmetic.compare.v1",
        }
    }

    pub fn verifier(self) -> &'static str {
        match self {
            Self::SumV1 => "sum_i128_v1",
            Self::CompareV1 => "compare_i128_v1",
        }
    }

    pub fn execute(self, a: i64, b: i64) -> Option<i64> {
        match self {
            Self::SumV1 => a.checked_add(b),
            Self::CompareV1 => Some(match a.cmp(&b) {
                std::cmp::Ordering::Less => -1,
                std::cmp::Ordering::Equal => 0,
                std::cmp::Ordering::Greater => 1,
            }),
        }
    }

    /// Independent widened arithmetic checks the stored inputs and output.
    pub fn verify(self, a: i64, b: i64, result: i64) -> bool {
        let a = i128::from(a);
        let b = i128::from(b);
        let expected = match self {
            Self::SumV1 => a + b,
            Self::CompareV1 => (a - b).signum(),
        };
        expected == i128::from(result)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn deny_unknown_capabilities_and_false_results() {
        assert!(Capability::parse("shell").is_none());
        assert!(Capability::parse("arithmetic.sum.v2").is_none());
        assert!(!Capability::SumV1.verify(20, 22, 43));
        assert_eq!(Capability::SumV1.execute(i64::MAX, 1), None);
    }

    #[test]
    fn independent_verification_at_numeric_boundaries() {
        for a in [i64::MIN, -1, 0, 1, i64::MAX] {
            for b in [i64::MIN, -1, 0, 1, i64::MAX] {
                for cap in [Capability::SumV1, Capability::CompareV1] {
                    if let Some(result) = cap.execute(a, b) {
                        assert!(cap.verify(a, b, result));
                        assert!(!cap.verify(a, b, result.wrapping_add(1)));
                    }
                }
            }
        }
    }
}
