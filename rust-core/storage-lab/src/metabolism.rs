//! Explicitly bounded arithmetic diagnostic, not general workload admission.
//! Heavy work remains denied by the canonical governor when thermal is absent.
use crate::life::{cpu_ticks, observe, platform_observer_active, Health, Ledger};
use crate::{Error, Result, Store};
use std::time::Instant;
use triade_core::governor::{admit, Decision, Work};

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum ProbeDecision {
    AuthorizedDiagnostic,
    Disabled,
    MemoryLimited,
    RssLimited,
    HeartbeatUnverified,
}

pub fn diagnostic_gate(
    enabled: bool,
    available_kib: i64,
    rss_kib: i64,
    health: Health,
) -> ProbeDecision {
    diagnostic_gate_with_cap(enabled,available_kib,rss_kib,health,128*1024)
}
fn diagnostic_gate_with_cap(enabled:bool,available_kib:i64,rss_kib:i64,health:Health,cap:i64)->ProbeDecision{
    if !enabled {
        ProbeDecision::Disabled
    } else if available_kib < 512 * 1024 {
        ProbeDecision::MemoryLimited
    } else if rss_kib <= 0 || rss_kib > cap {
        ProbeDecision::RssLimited
    } else if health != Health::Fresh {
        ProbeDecision::HeartbeatUnverified
    } else {
        ProbeDecision::AuthorizedDiagnostic
    }
}

#[derive(Debug)]
pub struct CycleReceipt {
    pub cycle: i64,
    pub mission: i64,
    pub result: i64,
    pub elapsed_ms: u128,
    pub cpu_ticks: u64,
    pub rss_kib: i64,
}

pub fn cycle(ledger: &mut Ledger, queue: &mut Store, enabled: bool) -> Result<CycleReceipt> {
    // No caller-provided operands, arbitrary capabilities, or shell.
    // This is an isolated, fixed pure arithmetic diagnostic.
    if !enabled {
        return Err(Error::InvalidInput);
    }
    let start = Instant::now();
    let cpu_before = cpu_ticks()?;
    // ART/UI process baseline is distinct from the shell-only probe.
    let cap=if platform_observer_active(){384*1024}else{128*1024};
    let baseline=observe()?;
    let number = ledger.tick()?;
    let reading = observe()?;
    let (health, observed_cycle) = ledger.inspect()?;
    if number!=observed_cycle{return Err(Error::Conflict);}
    let decision=diagnostic_gate_with_cap(enabled,reading.available_kib,reading.rss_kib,health,cap);
    if decision!=ProbeDecision::AuthorizedDiagnostic{return Err(Error::DiagnosticDenied(decision));}
    if reading.rss_kib.saturating_sub(baseline.rss_kib)>16*1024{return Err(Error::DiagnosticOverBudget);}
    // Missing thermal data never becomes a fabricated normal reading.
    assert_eq!(admit(None, Work::Inference, true), Decision::MissingTelemetry);
    assert_eq!(admit(None, Work::Formation, true), Decision::MissingTelemetry);
    let now = reading.uptime_ms / 1000;
    let key = format!("diagnostic-{number}");
    let mission = queue.enqueue("metabolic-lab", &key, 20, 22, 1)?;
    let token = queue.claim("metabolic-lab", "diagnostic-worker", now, 30)?
        .ok_or(Error::Conflict)?;
    if token.id() != mission {
        // An unexpected queued item is not executed. The lease is cancelled.
        queue.cancel_unstarted(&token, observe()?.uptime_ms / 1000)?;
        return Err(Error::Conflict);
    }
    queue.start(&token, observe()?.uptime_ms / 1000)?;
    let value = queue.calculate(&token, observe()?.uptime_ms / 1000)?;
    let after = observe()?;
    let ticks = cpu_ticks()?.checked_sub(cpu_before).ok_or(Error::InvalidInput)?;
    let elapsed = start.elapsed().as_millis();
    // Detect over-budget work before completion; running mission stays
    // unverified and must be quarantined on lease recovery.
    if elapsed > 2000 || after.rss_kib > cap || after.available_kib < 512 * 1024 || after.rss_kib.saturating_sub(baseline.rss_kib)>16*1024 {
        return Err(Error::DiagnosticOverBudget);
    }
    queue.complete(&token, after.uptime_ms / 1000, value)?;
    if queue.status("metabolic-lab", mission)? != Some(("completed".into(), Some(value))) {
        return Err(Error::Conflict);
    }
    Ok(CycleReceipt {
        cycle: number, mission, result: value, elapsed_ms: elapsed,
        cpu_ticks: ticks, rss_kib: after.rss_kib,
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn only_explicit_bounded_diagnostics_are_admitted() {
        assert_eq!(diagnostic_gate_with_cap(true,1000000,300*1024,Health::Fresh,384*1024),ProbeDecision::AuthorizedDiagnostic);
        assert_eq!(diagnostic_gate_with_cap(true,1000000,385*1024,Health::Fresh,384*1024),ProbeDecision::RssLimited);
        assert_eq!(diagnostic_gate(false, 1000000, 5000, Health::Fresh), ProbeDecision::Disabled);
        assert_eq!(diagnostic_gate(true, 1000, 5000, Health::Fresh), ProbeDecision::MemoryLimited);
        assert_eq!(diagnostic_gate(true, 1000000, 200000, Health::Fresh), ProbeDecision::RssLimited);
        assert_eq!(diagnostic_gate(true, 1000000, 5000, Health::Stale), ProbeDecision::HeartbeatUnverified);
        assert_eq!(diagnostic_gate(true, 1000000, 5000, Health::Fresh), ProbeDecision::AuthorizedDiagnostic);
    }
}
