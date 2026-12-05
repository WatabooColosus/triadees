use std::path::Path;
use std::time::Duration;
use triade_storage_lab::life::{Health, Ledger};
use triade_storage_lab::{metabolism, Store};

fn main() {
    let args:Vec<String>=std::env::args().collect();
    assert_eq!(args.len(),4,"metabolic-runner-probe LIFE_DB QUEUE_DB run|verify");
    let mut life=Ledger::open(Path::new(&args[1])).expect("isolated life DB");
    let mut queue=Store::open(Path::new(&args[2])).expect("isolated mission DB");
    match args[3].as_str() {
        "run" => {
            assert_eq!(life.inspect().unwrap(),(Health::Missing,0));
            assert!(metabolism::cycle(&mut life,&mut queue,false).is_err());
            assert_eq!(life.inspect().unwrap(),(Health::Missing,0));
            for i in 1..=3 {
                let r=metabolism::cycle(&mut life,&mut queue,true).expect("authorized bounded diagnostic");
                assert_eq!((r.cycle,r.mission,r.result),(i,i,42));
                println!("METABOLIC_RUNNER_RECEIPT cycle={} mission={} result={} elapsed_ms={} cpu_ticks={} rss_kib={} thermal=unknown inference=blocked",r.cycle,r.mission,r.result,r.elapsed_ms,r.cpu_ticks,r.rss_kib);
                if i<3 {std::thread::sleep(Duration::from_secs(5));}
            }
            life.stop().expect("clean stop");
        }
        "verify" => {
            assert_eq!(life.inspect().unwrap(),(Health::Stopped,3));
            for id in 1..=3 {
                assert_eq!(queue.status("metabolic-lab",id).unwrap(),Some(("completed".into(),Some(42))));
                assert!(queue.status("different-owner",id).unwrap().is_none());
            }
            assert_eq!(queue.integrity().unwrap(),"ok");
            assert_eq!(life.integrity().unwrap(),"ok");
            println!("METABOLIC_RUNNER_RECOVERY_PASS cycles=3 verified_missions=3 result=42 thermal=unknown inference=blocked production=false");
        }
        _=>panic!("unknown laboratory operation"),
    }
}
