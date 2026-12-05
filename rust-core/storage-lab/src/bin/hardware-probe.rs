//! Read-only hardware observation lab. No workload execution or permission changes.
//! Android shell/sysfs visibility is not Android application visibility.
//! Temperatures in millidegrees are NOT Android thermal severity.
#![forbid(unsafe_code)]
use std::{fs, io::Read, path::Path};
use triade_core::governor::{admit, Decision, Work};
use triade_storage_lab::life;

const MAX_READ: u64 = 64 * 1024;
const MAX_ENTRIES: usize = 128;

fn read(path: &Path) -> Option<String> {
    let mut raw = String::new();
    fs::File::open(path).ok()?.take(MAX_READ + 1).read_to_string(&mut raw).ok()?;
    if raw.len() as u64 > MAX_READ { return None; }
    Some(raw)
}

fn unsigned(raw: &str, max: u64) -> Option<u64> {
    let n: u64 = raw.trim().parse().ok()?;
    (n <= max).then_some(n)
}

fn temp_mc(raw: &str) -> Option<i64> {
    let n: i64 = raw.trim().parse().ok()?;
    (-100_000..=250_000).contains(&n).then_some(n)
}

fn memory_kib(raw: &str) -> Option<u64> {
    let mut f = raw.lines().find_map(|l| l.strip_prefix("MemAvailable:"))?.split_whitespace();
    let n = unsigned(f.next()?, u64::MAX)?;
    if f.next() != Some("kB") || f.next().is_some() { return None; }
    Some(n)
}

fn pressure_avg10(raw: &str) -> Option<f64> {
    let line = raw.lines().find(|l| l.starts_with("some "))?;
    let n: f64 = line.split_whitespace().find_map(|f| f.strip_prefix("avg10="))?.parse().ok()?;
    (n.is_finite() && (0.0..=100.0).contains(&n)).then_some(n)
}

fn battery_status(raw: &str) -> Option<&'static str> {
    match raw.trim() {
        "Charging" => Some("charging"),
        "Discharging" => Some("discharging"),
        "Not charging" => Some("not_charging"),
        "Full" => Some("full"),
        _ => None,
    }
}

fn entries(root: &Path) -> impl Iterator<Item = std::path::PathBuf> {
    fs::read_dir(root).ok().into_iter().flatten().take(MAX_ENTRIES)
        .filter_map(|e| e.ok().map(|e| e.path()))
}

fn safe_label(raw: &str) -> String {
    raw.trim().chars().take(64).map(|c| {
        if c.is_ascii_alphanumeric() || matches!(c, '_' | '-' | '.') { c } else { '_' }
    }).collect()
}

fn main() {
    let memory = read(Path::new("/proc/meminfo")).as_deref().and_then(memory_kib);
    let pressure = read(Path::new("/proc/pressure/memory")).as_deref().and_then(pressure_avg10);
    let cpus = std::thread::available_parallelism().ok().map(|n| n.get());
    let process = life::observe().ok();
    println!("MEMORY source=procfs available_kib={memory:?} pressure_some_avg10={pressure:?}");
    println!("CPU source=available_parallelism logical_available={cpus:?} process_ticks={:?} rss_kib={:?}", life::cpu_ticks().ok(), process.map(|p| p.rss_kib));
    let mut thermal_count = 0;
    for p in entries(Path::new("/sys/class/thermal")) {
        if !p.file_name().and_then(|s| s.to_str()).is_some_and(|s| s.starts_with("thermal_zone")) { continue; }
        let Some(t) = read(&p.join("temp")).as_deref().and_then(temp_mc) else { continue; };
        let Some(kind) = read(&p.join("type")) else { continue; };
        thermal_count += 1;
        println!("THERMAL source=sysfs kind={} millidegrees_c={t}", safe_label(&kind));
    }
    let mut battery_count = 0;
    for p in entries(Path::new("/sys/class/power_supply")) {
        if read(&p.join("type")).as_deref().map(str::trim) != Some("Battery") { continue; }
        let capacity = read(&p.join("capacity")).as_deref().and_then(|r| unsigned(r, 100));
        let status = read(&p.join("status")).as_deref().and_then(battery_status);
        if capacity.is_some() || status.is_some() {
            battery_count += 1;
            println!("BATTERY source=sysfs capacity_percent={capacity:?} status={status:?}");
        }
    }
    let drm = entries(Path::new("/dev/dri")).filter(|p| p.file_name().and_then(|s| s.to_str()).is_some_and(|s| s.starts_with("renderD"))).count();
    let kgsl = Path::new("/dev/kgsl-3d0").exists();
    println!("GPU device_node_hints_drm={drm} kgsl={kgsl} acceleration=unverified");
    println!("SENSOR_SUMMARY thermal_readable={thermal_count} battery_readable={battery_count} zero_means_not_observed=true");
    // No trusted platform severity in this CLI. Do not infer severity from sysfs.
    for w in [Work::Maintenance, Work::Inference, Work::Formation] {
        assert_eq!(admit(None, w, true), Decision::MissingTelemetry);
    }
    println!("HARDWARE_OBSERVATION_PASS thermal_severity=unknown inference=blocked formation=blocked production=false");
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn rejects_invalid_sensor_values() {
        assert_eq!(unsigned("100\n", 100), Some(100));
        assert_eq!(unsigned("101", 100), None);
        assert_eq!(unsigned("-1", 100), None);
        assert_eq!(temp_mc("42000"), Some(42000));
        assert_eq!(temp_mc("999999"), None);
        assert_eq!(memory_kib("MemAvailable: 1024 kB\n"), Some(1024));
        assert_eq!(memory_kib("MemAvailable: 12 MB"), None);
        assert_eq!(memory_kib("MemAvailable: 12 kB junk"), None);
        assert_eq!(memory_kib("MemFree: 12 kB"), None);
        assert_eq!(pressure_avg10("some avg10=1.25 avg60=0.0 total=20"), Some(1.25));
        assert_eq!(pressure_avg10("some avg10=NaN"), None);
        assert_eq!(pressure_avg10("some avg10=101"), None);
        assert_eq!(battery_status("Charging\n"), Some("charging"));
        assert_eq!(battery_status("Unknown"), None);
        assert_eq!(safe_label("cpu\nzone"), "cpu_zone");
    }
    #[test]
    fn missing_thermal_does_not_enable_work() {
        for w in [Work::Maintenance, Work::Inference, Work::Formation] {
            assert_eq!(admit(None, w, true), Decision::MissingTelemetry);
        }
    }
}
