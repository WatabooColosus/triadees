use std::path::Path;
use triade_core::adaptive::Planner;
use triade_storage_lab::{life::{Ledger,Health},physiology::Journal,Store};

fn main(){
    let a:Vec<String>=std::env::args().collect();
    assert_eq!(a.len(),5,"physiology-probe JOURNAL LIFE QUEUE interrupt|recover|verify");
    let mut life=Ledger::open(Path::new(&a[2])).unwrap();
    let mut queue=Store::open(Path::new(&a[3])).unwrap();
    let journal=Journal::open(Path::new(&a[1])).unwrap();
    let mut planner=Planner::default();
    match a[4].as_str(){
        "interrupt"=>{
            assert_eq!(journal.count("intent").unwrap(),0);
            assert_eq!(journal.count("verified").unwrap(),0);
            journal.record_model_block(&mut planner).unwrap();
            journal.diagnostic(&mut life,&mut queue,true).unwrap();
            panic!("expected process exit");
        }
        "recover"=>{
            assert_eq!(journal.count("intent").unwrap(),1);
            assert_eq!(journal.recover(&mut life,&mut queue).unwrap(),1);
            assert_eq!(journal.recover(&mut life,&mut queue).unwrap(),0);
            assert_eq!(journal.count("uncertain").unwrap(),1);
            assert_eq!(queue.status("metabolic-lab",1).unwrap(),Some(("completed".into(),Some(42))));
            journal.record_model_block(&mut planner).unwrap();
            assert_eq!(journal.diagnostic(&mut life,&mut queue,false).unwrap(),2);
        }
        "verify"=>{
            assert_eq!(journal.count("intent").unwrap(),0);
            assert_eq!(journal.count("uncertain").unwrap(),1);
            assert_eq!(journal.count("verified").unwrap(),1);
            assert_eq!(journal.count("blocked").unwrap(),2);
            assert_eq!(life.inspect().unwrap(),(Health::Stopped,2));
            assert_eq!(life.interruption_count().unwrap(),1);
            for id in 1..=2 {
                assert_eq!(queue.status("metabolic-lab",id).unwrap(),Some(("completed".into(),Some(42))));
            }
            assert_eq!(queue.status("metabolic-lab",3).unwrap(),None);
            assert_eq!(journal.integrity().unwrap(),"ok");
            assert_eq!(queue.integrity().unwrap(),"ok");
            assert_eq!(life.integrity().unwrap(),"ok");
            println!("PHYSIOLOGY_RECOVERY_PASS verified=1 uncertain=1 model_blocked=2 runner_completed=2 replayed=0 production=false");
        }
        _=>panic!("unknown mode"),
    }
}
