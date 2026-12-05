use std::fs;
use std::path::Path;
use triade_storage_lab::education_archive::{Archive, Evidence};

fn main() {
    let args: Vec<String> = std::env::args().collect();
    assert!(args.len()==3 || args.len()==4,"education-archive DB import|verify [EVIDENCE_DIR]");
    let mut archive=Archive::open(Path::new(&args[1])).expect("isolated education database");
    if args[2] == "feedback" {
        assert_eq!(args.len(),3);
        let feedback=archive.feedback("lab-fixture","luma-1").unwrap().expect("archived feedback");
        assert!(archive.feedback("different-owner","luma-1").unwrap().is_none());
        assert_eq!(archive.integrity().unwrap(),"ok");
        println!("QUALIA_FEEDBACK_PASS need={:?} proposal={} learned=false production=false",
            feedback.need,feedback.proposal.is_some());
        return;
    }
    let result=match args[2].as_str() {
        "import" => {
            assert_eq!(args.len(),4);
            let root=Path::new(&args[3]);
            let read=|name:&str| {
                let path=root.join(name);
                assert!(fs::metadata(&path).unwrap().len()<=65536);
                fs::read_to_string(path).unwrap()
            };
            let e=Evidence{specification:read("candidate.txt"),lesson:read("lesson.txt"),pre:read("pre.tsv"),post:read("post.tsv")};
            let result=archive.record("lab-fixture","luma-1",&e).expect("rescore evidence");
            assert_eq!(archive.record("lab-fixture","luma-1",&e).unwrap(),result);
            result
        }
        "verify" => {
            assert_eq!(args.len(),3);
            archive.recover("lab-fixture","luma-1").unwrap().expect("persisted session")
        }
        _ => panic!("unknown laboratory operation")
    };
    assert!(archive.recover("different-owner","luma-1").unwrap().is_none());
    assert_eq!(archive.integrity().unwrap(),"ok");
    println!("EDUCATION_ARCHIVE_PASS baseline={} post={} decision={:?} runs={} cases={} production=false",
        result.baseline.unwrap(),result.post.unwrap(),result.decision,result.runs,result.cases);
}
