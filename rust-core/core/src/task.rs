//! Portable projection of the original task and effect validation contracts.
//! Evidence flags describe observations supplied by trusted verifiers, not
//! independently verified effects. No task execution or storage occurs here.

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum State {
    Pending,
    Queued,
    Leased,
    Running,
    RetryWait,
    Recovered,
    Deferred,
    CompletionUncertain,
    Completed,
    Blocked,
    Skipped,
    DryRun,
    Observed,
    Cancelled,
    Failed,
    DeadLetter,
    Timeout,
    LeaseLost,
}

impl State {
    pub fn parse(value: &str) -> Option<Self> {
        Some(match value {
            "pending" => Self::Pending,
            "queued" => Self::Queued,
            "leased" => Self::Leased,
            "running" => Self::Running,
            "retry_wait" => Self::RetryWait,
            "recovered" => Self::Recovered,
            "deferred" => Self::Deferred,
            "completion_uncertain" => Self::CompletionUncertain,
            "completed" => Self::Completed,
            "blocked" => Self::Blocked,
            "skipped" => Self::Skipped,
            "dry_run" => Self::DryRun,
            "observed" => Self::Observed,
            "cancelled" => Self::Cancelled,
            "failed" => Self::Failed,
            "dead_letter" => Self::DeadLetter,
            "timeout" => Self::Timeout,
            "lease_lost" => Self::LeaseLost,
            _ => return None,
        })
    }

    pub fn is_active(self) -> bool {
        matches!(
            self,
            Self::Pending
                | Self::Queued
                | Self::Leased
                | Self::Running
                | Self::RetryWait
                | Self::Recovered
                | Self::Deferred
                | Self::CompletionUncertain
        )
    }

    pub fn is_failure(self) -> bool {
        matches!(
            self,
            Self::Failed | Self::DeadLetter | Self::Timeout | Self::LeaseLost
        )
    }

    pub fn is_in_flight(self) -> bool {
        matches!(
            self,
            Self::Leased | Self::Running | Self::CompletionUncertain
        )
    }

    pub fn is_execution_result(self) -> bool {
        !self.is_active() || self == Self::Deferred
    }
}

#[derive(Clone, Debug, Default)]
pub struct Receipt {
    pub verified: bool,
    pub postcondition_passed: bool,
    pub evidence_present: bool,
    pub verifier_present: bool,
    pub rollback_required: bool,
    pub rollback_ref_present: bool,
    pub irreversible: bool,
}

impl Receipt {
    pub fn validate(&self) -> Result<(), &'static str> {
        if self.verified {
            if !self.postcondition_passed {
                return Err("verified_effect_requires_passing_postcondition");
            }
            if !self.evidence_present {
                return Err("verified_effect_requires_evidence");
            }
            if !self.verifier_present {
                return Err("verified_effect_requires_verifier");
            }
            if self.rollback_required && !self.rollback_ref_present {
                return Err("reversible_effect_requires_rollback_ref");
            }
            if self.rollback_required && self.irreversible {
                return Err("effect_cannot_be_reversible_and_irreversible");
            }
        }
        Ok(())
    }
}

#[derive(Clone, Debug)]
pub struct Execution {
    pub status: State,
    pub executed: bool,
    pub effect_applied: bool,
    pub evidence_present: bool,
    pub observation_justified: bool,
    pub effect_expected: bool,
    pub artifact_required: bool,
    pub artifact_present: bool,
    pub postcondition_passed: bool,
    pub receipt: Option<Receipt>,
}

impl Execution {
    pub fn validate(&self) -> Result<(), &'static str> {
        if !self.status.is_execution_result() {
            return Err("invalid_execution_status");
        }
        if let Some(receipt) = &self.receipt {
            receipt.validate()?;
        }
        if self.status == State::Completed {
            if !self.executed {
                return Err("completed_requires_executed_true");
            }
            if !self.evidence_present && !self.observation_justified {
                return Err("completed_requires_evidence_or_observation_justification");
            }
            if self.effect_expected && !self.effect_applied {
                return Err("completed_effect_requires_effect_applied_true");
            }
            if !self
                .receipt
                .as_ref()
                .is_some_and(|receipt| receipt.verified)
            {
                return Err("completed_requires_verified_effect_receipt");
            }
            if self.artifact_required && !self.artifact_present {
                return Err("completed_requires_artifact");
            }
        }
        if self.executed
            && matches!(
                self.status,
                State::Blocked | State::Skipped | State::DryRun | State::Observed | State::Deferred
            )
        {
            return Err("nonexecuted_status_requires_executed_false");
        }
        if self.status.is_failure() && self.postcondition_passed {
            return Err("failed_result_cannot_claim_passing_postcondition");
        }
        if self.status == State::DryRun && self.effect_applied {
            return Err("dry_run_cannot_apply_effect");
        }
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn completion_uncertain_stays_active() {
        assert!(State::CompletionUncertain.is_active());
        assert!(State::CompletionUncertain.is_in_flight());
        assert!(!State::CompletionUncertain.is_execution_result());
        assert!(State::Deferred.is_execution_result());
        assert!(State::LeaseLost.is_failure());
        assert!(State::parse("invented").is_none());
    }

    #[test]
    fn receipt_rejects_unverified_effect_claim() {
        let receipt = Receipt {
            verified: true,
            ..Receipt::default()
        };
        assert_eq!(
            receipt.validate(),
            Err("verified_effect_requires_passing_postcondition")
        );
    }
}
