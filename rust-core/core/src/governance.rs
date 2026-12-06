//! Projection of the original neuron status/effect matrix.
//! Status grants no OS permission; an authenticated registry is still required.

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Status {
    Candidate,
    Experimental,
    ActiveAssistant,
    TrustedWorker,
    Stable,
    Rejected,
    NeedsChanges,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Effect {
    Observe,
    Diagnose,
    ProposeLearning,
    InfluencePlan,
    InfluenceResponse,
    WriteExperimentalMemory,
    RequestStablePromotion,
}

pub fn allows(status: Status, effect: Effect, identity_core: bool) -> bool {
    use Effect::*;
    use Status::*;
    if identity_core && matches!(effect, WriteExperimentalMemory | RequestStablePromotion) {
        return false;
    }
    match status {
        Rejected | NeedsChanges => false,
        Candidate => matches!(effect, Observe | Diagnose),
        Experimental => matches!(effect, Observe | Diagnose | ProposeLearning),
        ActiveAssistant => matches!(effect, Observe | Diagnose | ProposeLearning | InfluencePlan),
        TrustedWorker => effect != RequestStablePromotion,
        Stable => true,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn no_self_promotion_or_identity_write() {
        assert!(!allows(Status::Candidate, Effect::InfluenceResponse, false));
        assert!(!allows(
            Status::Stable,
            Effect::WriteExperimentalMemory,
            true
        ));
        assert!(!allows(
            Status::TrustedWorker,
            Effect::RequestStablePromotion,
            false
        ));
    }
}
