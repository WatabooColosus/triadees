//! Controlled synthetic context-transfer experiment, not weight training.
//! Fresh model context on each call; baseline and candidate in separate processes.
use std::fs::{self, OpenOptions};
use std::io::Write;
use std::path::Path;
use triade_core::education::{evaluate, Decision, Measurement};
use triade_core::governance::{allows, Effect, Status};

const LESSON: &str = "In the fictional Luma inventory, objects with a copper seal go to shelf NORI. Objects with a silver seal go to shelf VEK.";
const SYSTEM: &str = "Return exactly one shelf code: NORI, VEK or UNKNOWN if no rule is available.";
const CASES: [(&str, &str, &str); 5] = [
    ("c1", "A box has a copper seal. Which shelf?", "NORI"),
    ("c2", "Where should a sphere marked with silver go?", "VEK"),
    ("c3", "A cylinder arrives with a silver seal. Give its destination.", "VEK"),
    ("c4", "Destination for a triangular part with a copper seal?", "NORI"),
    ("c5", "A copper-marked parcel is ready for storage. Name its shelf.", "NORI"),
];
const SPEC: &str = "candidate=neurona_transferencia_conceptual_lab\nmission=apply fictional inventory rules to unseen examples\ndomain=learning\nstatus=candidate\nweights_changed=false\n";
const PRE_RUNS: [&str; 5] = ["pre1", "pre2", "pre3", "pre4", "pre5"];
const POST_RUNS: [&str; 5] = ["post1", "post2", "post3", "post4", "post5"];

fn write_new(path: &Path, content: &str) {
    let mut file = OpenOptions::new().write(true).create_new(true).open(path).unwrap();
    file.write_all(content.as_bytes()).unwrap();
    file.sync_all().unwrap();
}

fn score(output: &str, expected: &str) -> u16 {
    if output.trim().trim_matches(|c: char| matches!(c, '.' | '`' | '"' | '\'')).eq_ignore_ascii_case(expected) {
        10000
    } else {
        0
    }
}

fn hex(input: &str) -> String {
    input.as_bytes().iter().map(|b| format!("{b:02x}")).collect::<Vec<_>>().join("")
}

fn unhex(input: &str) -> String {
    assert!(input.len() <= 131072 && input.len() % 2 == 0);
    assert!(input.bytes().all(|b| b.is_ascii_hexdigit()));
    let bytes = (0..input.len()).step_by(2)
        .map(|i| u8::from_str_radix(&input[i..i+2], 16).unwrap()).collect();
    String::from_utf8(bytes).unwrap()
}

fn measure(model: &str, system: &str, phase: &str) -> String {
    let mut rows = String::new();
    for (case, question, expected) in CASES {
        let (out, stats) = super::generate(model, system, question, 16).expect("actual model call");
        let value = score(&out, expected);
        println!("TEACHING_OBSERVATION phase={phase} case={case} score={value} tokens={} output={out:?}", stats[1]);
        rows.push_str(&format!("{case}\t{}\t{}\n", stats[1], hex(&out)));
    }
    rows
}

fn read_measurements(path: &Path, post: bool) -> Vec<Measurement<'static>> {
    let raw = fs::read_to_string(path).unwrap();
    let rows: Vec<_> = raw.lines().collect();
    assert_eq!(rows.len(), CASES.len());
    rows.iter().enumerate().map(|(i, row)| {
        let fields: Vec<_> = row.split('\t').collect();
        assert_eq!(fields.len(), 3);
        assert_eq!(fields[0], CASES[i].0);
        let tokens: u32 = fields[1].parse().unwrap();
        assert!((1..=16).contains(&tokens));
        let output = unhex(fields[2]);
        Measurement {
            run: if post { POST_RUNS[i] } else { PRE_RUNS[i] },
            case: CASES[i].0,
            score: score(&output, CASES[i].2),
            measured_at: if post { 3 } else { 1 },
        }
    }).collect()
}

pub fn run(model: &str, phase: &str, root: &Path) {
    assert!(root.is_dir() && !fs::symlink_metadata(root).unwrap().file_type().is_symlink());
    let before = root.join("pre.tsv");
    let lesson = root.join("lesson.txt");
    let spec = root.join("candidate.txt");
    let after = root.join("post.tsv");
    match phase {
        "pre" => {
            assert!(!before.exists() && !lesson.exists() && !spec.exists() && !after.exists());
            let observations = measure(model, SYSTEM, "pre");
            write_new(&before, &observations);
            println!("TEACHING_BASELINE_SAVED calls=5");
        }
        "post" => {
            let baseline = read_measurements(&before, false);
            let deficits = baseline.iter().filter(|m| m.score < 10000).count();
            println!("TEACHING_NEED_OBSERVED deficits={deficits}/5");
            assert!(!lesson.exists() && !spec.exists() && !after.exists());
            assert!(allows(Status::Candidate, Effect::Diagnose, false));
            assert!(!allows(Status::Candidate, Effect::InfluenceResponse, false));
            // A manually specified candidate, not autonomous code generation.
            write_new(&spec, SPEC);
            write_new(&lesson, LESSON);
            let material = fs::read_to_string(&lesson).unwrap();
            assert_eq!(material, LESSON);
            let system = format!("{SYSTEM} {material}");
            let observations = measure(model, &system, "post");
            write_new(&after, &observations);
            println!("TEACHING_POST_SAVED calls=5");
        }
        "verify" => {
            assert_eq!(fs::read_to_string(&lesson).unwrap(), LESSON);
            assert_eq!(fs::read_to_string(&spec).unwrap(), SPEC);
            let pre = read_measurements(&before, false);
            let post = read_measurements(&after, true);
            let result = evaluate(&pre, &post, 2);
            assert_eq!(result.runs, 5);
            assert_eq!(result.cases, 5);
            assert!(!matches!(result.decision, Decision::Invalid | Decision::Insufficient));
            let report = format!(
                "TEACHING_PERSISTED_PASS calls=10 baseline={} post={} decision={:?} weights_changed=false production=false",
                result.baseline.unwrap(), result.post.unwrap(), result.decision
            );
            write_new(&root.join("report.txt"), &format!("{report}\n"));
            println!("{report}");
        }
        _ => panic!("unknown teaching phase"),
    }
}
