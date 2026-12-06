use std::path::Path;
use std::time::Duration;
use triade_storage_lab::life::{observe, Health, Ledger};
use triade_storage_lab::{metabolism, Store};

fn main() {
    let args: Vec<String> = std::env::args().collect();
    assert_eq!(args.len(), 4, "supervisor-recovery-probe LIFE_DB QUEUE_DB interrupt|recover|verify");
    let path = Path::new(&args[1]);
    let mut ledger = Ledger::open(path).unwrap();
    let mut queue = Store::open(Path::new(&args[2])).unwrap();
    match args[3].as_str() {
        "interrupt" => {
            let receipt = metabolism::cycle(&mut ledger, &mut queue, true).unwrap();
            assert_eq!((receipt.cycle, receipt.mission, receipt.result), (1,1,42));
            let mut other = Ledger::open(path).unwrap();
            assert!(other.reconcile_interrupted().is_err());
            drop(other);
            assert_eq!(ledger.inspect().unwrap(), (Health::Fresh,1));
            assert_eq!(ledger.interruption_count().unwrap(),0);
            let now = observe().unwrap().uptime_ms / 1000;
            let id = queue.enqueue("metabolic-lab","interrupted-test",20,22,2).unwrap();
            let token = queue.claim("metabolic-lab","interrupted-worker",now,5).unwrap().unwrap();
            assert_eq!(token.id(),id);
            assert_eq!(id,2);
            queue.start(&token,observe().unwrap().uptime_ms/1000).unwrap();
            assert_eq!(queue.calculate(&token,observe().unwrap().uptime_ms/1000).unwrap(),42);
            assert_eq!(queue.status("metabolic-lab",2).unwrap(),Some(("running".into(),None)));
            println!("SUPERVISOR_INTERRUPTION_ARMED cycle=1 running_mission=2 live_recovery_denied=true");
            // No destructors or clean stop. OS releases SQLite writer reservation.
            std::process::exit(77);
        }
        "recover" => {
            assert!(ledger.reconcile_interrupted().unwrap());
            assert_eq!(ledger.inspect().unwrap(),(Health::Interrupted,1));
            assert_eq!(ledger.interruption_count().unwrap(),1);
            assert!(!ledger.reconcile_interrupted().unwrap());
            // Same-boot test only. Wait for the real expired lease, not a fake clock.
            std::thread::sleep(Duration::from_secs(6));
            let now=observe().unwrap().uptime_ms/1000;
            assert_eq!(queue.recover_expired("metabolic-lab",now).unwrap(),1);
            assert_eq!(queue.status("metabolic-lab",2).unwrap(),Some(("completion_uncertain".into(),None)));
            assert!(queue.claim("metabolic-lab","recovery-worker",now,30).unwrap().is_none());
            let receipt=metabolism::cycle(&mut ledger,&mut queue,true).unwrap();
            assert_eq!((receipt.cycle,receipt.mission,receipt.result),(2,3,42));
            ledger.stop().unwrap();
            println!("SUPERVISOR_RECONCILE_PASS interrupted=1 quarantined=1 new_mission=3");
        }
        "verify" => {
            assert_eq!(ledger.inspect().unwrap(),(Health::Stopped,2));
            assert_eq!(ledger.interruption_count().unwrap(),1);
            for id in [1,3] {
                assert_eq!(queue.status("metabolic-lab",id).unwrap(),Some(("completed".into(),Some(42))));
            }
            assert_eq!(queue.status("metabolic-lab",2).unwrap(),Some(("completion_uncertain".into(),None)));
            assert_eq!(queue.integrity().unwrap(),"ok");
            assert_eq!(ledger.integrity().unwrap(),"ok");
            println!("SUPERVISOR_RECOVERY_PASS completed=2 uncertain=1 replayed=0 interruptions=1 production=false");
        }
        _=>panic!("unknown laboratory operation"),
    }
}
