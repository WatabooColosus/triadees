//! Experimental pure resource planner. No model I/O or execution permission.
//! Caller must provide trusted, monotonic, freshly observed platform data and
//! runtime residency. Reevaluate before every effect; never treat a plan as a receipt.
use crate::governor::{admit, Decision, Resources, Work};
use crate::model_router::{route, Inventory, Model, Role, Route};

const MAX_AGE_MS: u64 = 5_000;
const MIN_RECOVERY_MS: u64 = 10_000;
const MAX_SAMPLE_GAP_MS: u64 = 5_000;
const IDLE_UNLOAD_MS: u64 = 60_000;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Backend { Cpu, Vulkan, Npu }

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Power { External, Battery }

#[derive(Clone, Copy, Debug)]
pub struct Sample {
    pub sampled_at_ms: u64,
    pub available_mib: u64,
    pub thermal: u8,
    pub battery_percent: u8,
    pub power: Power,
    pub low_memory: bool,
}

#[derive(Clone, Copy, Debug, Default)]
pub struct BackendEvidence {
    pub cpu_inference_verified: bool,
    pub vulkan_inference_verified: bool,
    pub npu_inference_verified: bool,
}

#[derive(Clone, Copy, Debug)]
pub struct Demand {
    pub role: Role,
    pub model_peak_extra_mib: u64,
    pub backends: BackendEvidence,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Residency {
    Unknown,
    Empty,
    Loading,
    Unloading,
    Idle { model: Model, backend: Backend, idle_since_ms: u64 },
    Active { model: Model, backend: Backend },
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Reason {
    Unauthorized,
    MissingTelemetry,
    InvalidTelemetry,
    StaleTelemetry,
    LowBattery,
    FormationOnBattery,
    LowMemory,
    Thermal,
    Cooldown,
    MemoryBudget,
    Router(Route),
    NoVerifiedBackend,
    UnknownResidency,
    InvalidDemand,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Plan {
    Wait(Reason),
    Hold,
    AwaitTransition,
    PauseAtSafeBoundary(Reason),
    Unload,
    Load { model: Model, backend: Backend },
    Reuse { model: Model, backend: Backend },
}

#[derive(Default)]
pub struct Planner {
    last_sample_ms: Option<u64>,
    recovery_started_ms: Option<u64>,
    recovering: bool,
}

fn work(role: Role) -> Work {
    match role {
        Role::Creator | Role::Trainer => Work::Formation,
        _ => Work::Inference,
    }
}

fn floor(work: Work) -> u64 {
    match work {
        Work::Maintenance => 512,
        Work::Inference => 1536,
        Work::Formation => 2048,
    }
}

fn stop(residency: Residency, reason: Reason) -> Plan {
    match residency {
        Residency::Active { .. } => Plan::PauseAtSafeBoundary(reason),
        Residency::Idle { .. } => Plan::Unload,
        Residency::Loading | Residency::Unloading => Plan::AwaitTransition,
        _ => Plan::Wait(reason),
    }
}

fn backend_verified(e: BackendEvidence, b: Backend) -> bool {
    match b {
        Backend::Cpu => e.cpu_inference_verified,
        Backend::Vulkan => e.vulkan_inference_verified,
        Backend::Npu => e.npu_inference_verified,
    }
}

impl Planner {
    fn trip(&mut self, reason: Reason, residency: Residency) -> Plan {
        self.recovering = true;
        self.recovery_started_ms = None;
        stop(residency, reason)
    }

    pub fn plan(
        &mut self,
        now_ms: u64,
        reading: Option<Sample>,
        residency: Residency,
        demand: Option<Demand>,
        inventory: Inventory,
        authorized: bool,
        allow_shared: bool,
    ) -> Plan {
        if !authorized {
            return self.trip(Reason::Unauthorized, residency);
        }
        let Some(s) = reading else {
            return self.trip(Reason::MissingTelemetry, residency);
        };
        if s.thermal > 6 || s.battery_percent > 100
            || s.sampled_at_ms > now_ms
            || self.last_sample_ms.is_some_and(|last| s.sampled_at_ms < last)
        {
            return self.trip(Reason::InvalidTelemetry, residency);
        }
        if now_ms - s.sampled_at_ms > MAX_AGE_MS {
            return self.trip(Reason::StaleTelemetry, residency);
        }
        let previous = self.last_sample_ms;
        self.last_sample_ms = Some(s.sampled_at_ms);
        if s.thermal > 2 {
            return self.trip(Reason::Thermal, residency);
        }
        if s.low_memory || s.available_mib < 512 {
            return self.trip(Reason::LowMemory, residency);
        }
        if s.power == Power::Battery && s.battery_percent <= 15 {
            return self.trip(Reason::LowBattery, residency);
        }
        // Hysteresis: recovery needs fresh observations spanning ten seconds,
        // no sample gap over five seconds, and stricter recovery thresholds.
        if self.recovering {
            let comfortable = s.thermal <= 1 && s.available_mib >= 768
                && (s.power == Power::External || s.battery_percent >= 20);
            if !comfortable {
                self.recovery_started_ms = None;
                return stop(residency, Reason::Cooldown);
            }
            if previous.is_none_or(|p| s.sampled_at_ms - p > MAX_SAMPLE_GAP_MS) {
                self.recovery_started_ms = None;
            }
            let start = *self.recovery_started_ms.get_or_insert(s.sampled_at_ms);
            if s.sampled_at_ms - start < MIN_RECOVERY_MS {
                return stop(residency, Reason::Cooldown);
            }
            self.recovering = false;
            self.recovery_started_ms = None;
        }
        match residency {
            Residency::Unknown => return Plan::Wait(Reason::UnknownResidency),
            Residency::Loading | Residency::Unloading => return Plan::AwaitTransition,
            _ => {}
        }
        let Some(d) = demand else {
            return match residency {
                Residency::Idle { idle_since_ms, .. } if idle_since_ms > now_ms =>
                    Plan::Wait(Reason::InvalidTelemetry),
                Residency::Idle { idle_since_ms, .. } if now_ms - idle_since_ms >= IDLE_UNLOAD_MS =>
                    Plan::Unload,
                _ => Plan::Hold,
            };
        };
        if d.model_peak_extra_mib == 0 {
            return stop(residency, Reason::InvalidDemand);
        }
        let work = work(d.role);
        if work == Work::Formation && s.power == Power::Battery {
            return stop(residency, Reason::FormationOnBattery);
        }
        let resources = Some(Resources { available_mib: s.available_mib, thermal: s.thermal });
        let decision = admit(resources, work, true);
        if decision != Decision::Allowed {
            return stop(residency, Reason::Router(Route::Denied(decision)));
        }
        let model = match route(d.role, inventory, resources, true, false, allow_shared) {
            Route::Selected { model, .. } => model,
            other => return stop(residency, Reason::Router(other)),
        };
        // An active workload is never replaced or double-dispatched.
        if let Residency::Active { model: active, backend } = residency {
            if active != model || !backend_verified(d.backends, backend) {
                return Plan::PauseAtSafeBoundary(Reason::NoVerifiedBackend);
            }
            return Plan::Hold;
        }
        // Conservative provisional ordering: CPU on battery; when plugged in,
        // prefer a backend with verified model inference (not a compute probe).
        let order = if s.power == Power::Battery {
            [Backend::Cpu, Backend::Vulkan, Backend::Npu]
        } else {
            [Backend::Npu, Backend::Vulkan, Backend::Cpu]
        };
        let Some(backend) = order.into_iter().find(|b| backend_verified(d.backends, *b)) else {
            return stop(residency, Reason::NoVerifiedBackend);
        };
        let Some(required) = floor(work).checked_add(d.model_peak_extra_mib) else {
            return stop(residency, Reason::MemoryBudget);
        };
        if s.available_mib < required {
            return stop(residency, Reason::MemoryBudget);
        }
        match residency {
            Residency::Empty => Plan::Load { model, backend },
            Residency::Idle { model: loaded, backend: current, .. }
                if loaded == model && backend_verified(d.backends, current) =>
                Plan::Reuse { model, backend: current },
            Residency::Idle { .. } => Plan::Unload,
            _ => Plan::Hold,
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    fn sample(t: u64) -> Sample {
        Sample { sampled_at_ms:t, available_mib:4096, thermal:0,
            battery_percent:90, power:Power::External, low_memory:false }
    }
    fn demand(role: Role) -> Demand {
        Demand {role, model_peak_extra_mib:512, backends:BackendEvidence {
            cpu_inference_verified:true, ..Default::default() } }
    }
    fn inventory() -> Inventory {
        Inventory {qwen_verified:true,nomic_verified:true,
            generation_backend_ready:true,embedding_backend_ready:true}
    }
    fn run(p:&mut Planner,t:u64,s:Sample,r:Residency,d:Demand) -> Plan {
        p.plan(t,Some(s),r,Some(d),inventory(),true,true)
    }
    #[test]
    fn refuses_stale_future_and_unknown() {
        let mut p=Planner::default();
        let d=demand(Role::Central);
        assert_eq!(run(&mut p,6000,sample(0),Residency::Empty,d),Plan::Wait(Reason::StaleTelemetry));
        assert_eq!(run(&mut p,6000,sample(6001),Residency::Empty,d),Plan::Wait(Reason::InvalidTelemetry));
        assert_eq!(p.plan(6000,None,Residency::Empty,Some(d),inventory(),true,true),Plan::Wait(Reason::MissingTelemetry));
    }
    #[test]
    fn cooldown_needs_distinct_continuous_observations() {
        let mut p=Planner::default();
        let d=demand(Role::Central);
        let active=Residency::Active{model:Model::Qwen,backend:Backend::Cpu};
        assert_eq!(run(&mut p,0,Sample{thermal:3,..sample(0)},active,d),Plan::PauseAtSafeBoundary(Reason::Thermal));
        assert_eq!(run(&mut p,1000,sample(1000),Residency::Empty,d),Plan::Wait(Reason::Cooldown));
        assert_eq!(run(&mut p,5000,sample(1000),Residency::Empty,d),Plan::Wait(Reason::Cooldown));
        assert_eq!(run(&mut p,6000,sample(6000),Residency::Empty,d),Plan::Wait(Reason::Cooldown));
        assert_eq!(run(&mut p,11000,sample(11000),Residency::Empty,d),Plan::Load{model:Model::Qwen,backend:Backend::Cpu});
    }
    #[test]
    fn sample_gap_resets_recovery() {
        let mut p=Planner::default();
        let d=demand(Role::Central);
        run(&mut p,0,Sample{thermal:3,..sample(0)},Residency::Empty,d);
        run(&mut p,1000,sample(1000),Residency::Empty,d);
        assert_eq!(run(&mut p,12000,sample(12000),Residency::Empty,d),Plan::Wait(Reason::Cooldown));
    }
    #[test]
    fn one_resident_and_no_duplicate_active_dispatch() {
        let mut p=Planner::default();
        let idle=Residency::Idle{model:Model::Qwen,backend:Backend::Cpu,idle_since_ms:0};
        assert_eq!(run(&mut p,0,sample(0),idle,demand(Role::Central)),Plan::Reuse{model:Model::Qwen,backend:Backend::Cpu});
        assert_eq!(run(&mut p,1,sample(1),idle,demand(Role::Embedding)),Plan::Unload);
        assert_eq!(run(&mut p,2,sample(2),Residency::Unloading,demand(Role::Embedding)),Plan::AwaitTransition);
        assert_eq!(run(&mut p,3,sample(3),Residency::Empty,demand(Role::Embedding)),Plan::Load{model:Model::Nomic,backend:Backend::Cpu});
        assert_eq!(run(&mut p,4,sample(4),Residency::Active{model:Model::Nomic,backend:Backend::Cpu},demand(Role::Embedding)),Plan::Hold);
    }
    #[test]
    fn energy_and_memory_limits() {
        let mut p=Planner::default();
        let battery=Sample{power:Power::Battery,..sample(0)};
        assert_eq!(run(&mut p,0,battery,Residency::Empty,demand(Role::Trainer)),Plan::Wait(Reason::FormationOnBattery));
        assert_eq!(run(&mut p,1,Sample{available_mib:2000,..sample(1)},Residency::Empty,demand(Role::Central)),Plan::Wait(Reason::MemoryBudget));
        assert_eq!(run(&mut p,2,Sample{battery_percent:15,power:Power::Battery,..sample(2)},Residency::Empty,demand(Role::Central)),Plan::Wait(Reason::LowBattery));
    }
    #[test]
    fn acceleration_requires_inference_evidence() {
        let mut p=Planner::default();
        let d=Demand{backends:BackendEvidence::default(),..demand(Role::Central)};
        assert_eq!(run(&mut p,0,sample(0),Residency::Empty,d),Plan::Wait(Reason::NoVerifiedBackend));
        let d=Demand{backends:BackendEvidence{vulkan_inference_verified:true,..Default::default()},..d};
        assert_eq!(run(&mut p,1,sample(1),Residency::Empty,d),Plan::Load{model:Model::Qwen,backend:Backend::Vulkan});
    }
    #[test]
    fn unload_after_idle_and_deny_unauthorized() {
        let mut p=Planner::default();
        let idle=Residency::Idle{model:Model::Qwen,backend:Backend::Cpu,idle_since_ms:0};
        assert_eq!(p.plan(59999,Some(sample(59999)),idle,None,inventory(),true,true),Plan::Hold);
        assert_eq!(p.plan(60000,Some(sample(60000)),idle,None,inventory(),true,true),Plan::Unload);
        assert_eq!(p.plan(60001,Some(sample(60001)),Residency::Empty,None,inventory(),false,true),Plan::Wait(Reason::Unauthorized));
    }
}
