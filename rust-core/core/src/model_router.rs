//! Initial routing policy. Inputs must come from trusted adapters.
use crate::governor::{admit, Decision, Resources, Work};

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Role {
    Central,
    Hypothalamus,
    Creator,
    Trainer,
    Embedding,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Model {
    Qwen,
    Nomic,
}

#[derive(Clone, Copy, Debug, Default)]
pub struct Inventory {
    pub qwen_verified: bool,
    pub nomic_verified: bool,
    pub generation_backend_ready: bool,
    pub embedding_backend_ready: bool,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Route {
    Selected { model: Model, shared: bool },
    Denied(Decision),
    MissingModel,
    MissingBackend,
    Busy,
    SharedModelNotAllowed,
}

pub fn route(
    role: Role,
    inventory: Inventory,
    reading: Option<Resources>,
    authorized: bool,
    busy: bool,
    allow_shared: bool,
) -> Route {
    let work = match role {
        Role::Creator | Role::Trainer => Work::Formation,
        _ => Work::Inference,
    };
    let decision = admit(reading, work, authorized);
    if decision != Decision::Allowed {
        return Route::Denied(decision);
    }
    if busy {
        return Route::Busy;
    }
    if role == Role::Embedding {
        if !inventory.embedding_backend_ready {
            return Route::MissingBackend;
        }
        return if inventory.nomic_verified {
            Route::Selected {
                model: Model::Nomic,
                shared: false,
            }
        } else {
            Route::MissingModel
        };
    }
    if !inventory.generation_backend_ready {
        return Route::MissingBackend;
    }
    if !inventory.qwen_verified {
        return Route::MissingModel;
    }
    let shared = role != Role::Central;
    if shared && !allow_shared {
        return Route::SharedModelNotAllowed;
    }
    Route::Selected {
        model: Model::Qwen,
        shared,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn policy_gates() {
        let inv = Inventory {
            qwen_verified: true,
            nomic_verified: true,
            generation_backend_ready: true,
            embedding_backend_ready: false,
        };
        let ram = Some(Resources {
            available_mib: 4096,
            thermal: 0,
        });
        assert_eq!(
            route(Role::Embedding, inv, ram, true, false, true),
            Route::MissingBackend
        );
        assert_eq!(
            route(Role::Creator, inv, ram, true, false, false),
            Route::SharedModelNotAllowed
        );
        assert_eq!(
            route(Role::Central, inv, ram, false, false, true),
            Route::Denied(Decision::Unauthorized)
        );
        assert_eq!(
            route(Role::Trainer, inv, None, true, false, true),
            Route::Denied(Decision::MissingTelemetry)
        );
        assert_eq!(
            route(Role::Central, inv, ram, true, true, true),
            Route::Busy
        );
        assert_eq!(
            route(
                Role::Central,
                Inventory::default(),
                ram,
                true,
                false,
                true
            ),
            Route::MissingBackend
        );
        assert_eq!(
            route(
                Role::Central,
                Inventory {
                    qwen_verified: false,
                    ..inv
                },
                ram,
                true,
                false,
                true
            ),
            Route::MissingModel
        );
    }
}
