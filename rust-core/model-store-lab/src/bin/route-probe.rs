//! Actual model hash verification; remaining inputs are laboratory fixtures.
use std::path::Path;
use triade_core::governor::Resources;
use triade_core::model_router::{route, Inventory, Model, Role, Route};
use triade_model_store_lab::{Store, NOMIC, QWEN};

fn main() {
    let args: Vec<String> = std::env::args().collect();
    assert_eq!(args.len(), 2, "route-probe PRIVATE_MODEL_ROOT");
    let store = Store::open(Path::new(&args[1])).expect("private lab root");
    let inventory = Inventory {
        qwen_verified: store.acquire(QWEN).is_ok(),
        nomic_verified: store.acquire(NOMIC).is_ok(),
        generation_backend_ready: true,
        embedding_backend_ready: false,
    };
    let resources = Some(Resources {
        available_mib: 4096,
        thermal: 0,
    });
    assert!(inventory.qwen_verified, "Qwen verification failed");
    assert_eq!(
        route(Role::Central, inventory, resources, true, false, false),
        Route::Selected {
            model: Model::Qwen,
            shared: false
        }
    );
    assert_eq!(
        route(Role::Creator, inventory, resources, true, false, false),
        Route::SharedModelNotAllowed
    );
    assert_eq!(
        route(Role::Trainer, inventory, resources, true, false, true),
        Route::Selected {
            model: Model::Qwen,
            shared: true
        }
    );
    assert_eq!(
        route(Role::Embedding, inventory, resources, true, false, true),
        Route::MissingBackend
    );
    println!("MODEL_ROUTE_LAB_PASS verified_qwen=true shared_explicit=true embedding_blocked=true telemetry=fixture backend=fixture");
}
