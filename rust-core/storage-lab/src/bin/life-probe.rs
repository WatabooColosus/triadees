use std::path::Path;
use std::time::Duration;
use triade_storage_lab::life::{observe, Health, Ledger};

fn main() {
    let args:Vec<String>=std::env::args().collect();
    assert_eq!(args.len(),3,"life-probe DB serve|inspect");
    let mut ledger=Ledger::open(Path::new(&args[1])).expect("isolated life ledger");
    match args[2].as_str() {
        "serve" => {
            for i in 0..6 {
                let cycle=ledger.tick().expect("real heartbeat");
                let r=observe().expect("procfs telemetry");
                println!("LIFE_TICK cycle={cycle} rss_kib={} available_kib={} uptime_ms={} mode=observe_only",r.rss_kib,r.available_kib,r.uptime_ms);
                if i<5 {std::thread::sleep(Duration::from_secs(5));}
            }
            ledger.stop().expect("clean stop");
        }
        "inspect" => {
            let (health,cycle)=ledger.inspect().unwrap();
            assert_eq!(ledger.integrity().unwrap(),"ok");
            println!("LIFE_INSPECT health={health:?} cycle={cycle} thermal=unknown runner=not_connected");
            if health==Health::Unverified || health==Health::Stale {std::process::exit(2);}
        }
        _=>panic!("unknown operation"),
    }
}
