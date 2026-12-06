use triade_core::governance::{allows, Effect, Status};

fn main() {
    let statuses = [
        Status::Candidate,
        Status::Experimental,
        Status::ActiveAssistant,
        Status::TrustedWorker,
        Status::Stable,
        Status::Rejected,
        Status::NeedsChanges,
    ];
    let effects = [
        Effect::Observe,
        Effect::Diagnose,
        Effect::ProposeLearning,
        Effect::InfluencePlan,
        Effect::InfluenceResponse,
        Effect::WriteExperimentalMemory,
        Effect::RequestStablePromotion,
    ];
    for status in statuses {
        for effect in effects {
            for identity in [false, true] {
                println!("{}", u8::from(allows(status, effect, identity)));
            }
        }
    }
}
