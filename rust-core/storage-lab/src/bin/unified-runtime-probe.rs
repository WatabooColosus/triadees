use std::path::Path;
use triade_storage_lab::neuron_registry::GovernanceGrant;
use triade_core::governance::Status;
use triade_core::crystal::{EpisodeKind,EpisodeOutcome};
use triade_core::experience_ontology::{Change,Association};
use triade_core::adaptive_qualia::{Action as AdaptiveAction,Target as AdaptiveTarget};
use triade_core::{ontology::{Triple,Relation,Answer},hybrid::ResultKind,trainer::{Case,Expected,IndependentEvidence},ontology::Polarity};
use triade_storage_lab::runtime::{Central as Runtime,Grants,MessageKind};
fn t(a:&str,b:&str)->Triple{Triple{subject:a.into(),relation:Relation::IsA,object:b.into()}}
fn grants()->Grants<'static>{Grants{scope:"lab",query:true,learning:true,diagnostic:true}}
fn main(){
    let a:Vec<String>=std::env::args().collect();assert_eq!(a.len(),3);
    let root=Path::new(&a[1]);let g=grants();
    let mut r=Runtime::open(root,"lab",g).unwrap();
    let admin=GovernanceGrant{scope:"lab",authorized:true};
    match a[2].as_str(){
        "observe"=>{
            r.seed_from_trusted_adapter(g,"seed",&t("b","c"),"seed:source","seed:review",1).unwrap();
            r.seed_from_trusted_adapter(g,"seed2",&t("d","e"),"seed:source2","seed:review2",2).unwrap();
            r.seed_from_trusted_adapter(g,"seed3",&t("a","e"),"seed:source3","seed:review3",3).unwrap();
            let deny=Grants{query:false,..g};
            assert!(r.query(deny,"denied","¿a es un tipo de b?").is_err());
            for id in ["obs1","obs2"]{
                let q=r.query(g,id,"¿a es un tipo de b?").unwrap();
                assert!(matches!(q.kind,ResultKind::Symbolic{answer:Answer::Unknown,..}));
                assert_eq!(q.model_calls,0);
            }
            assert!(r.query(g,"obs1","¿a es un tipo de b?").is_err());
            let frame=r.cognitive_frame(g,Some(&t("a","b"))).unwrap();
            assert_eq!(frame.crystal.lived.len(),2);
            assert_eq!(frame.crystal.recalled_refs.len(),2);
            assert_eq!(frame.crystal.historical_unknown,2);
            assert_eq!(frame.needs.len(),1);
            assert!(r.cognitive_frame(Grants{query:false,..g},None).is_err());
            assert_eq!(r.missions(g).unwrap().len(),1);
            assert!(r.stage_need(Grants{learning:false,..g},"r1",&t("a","b")).is_err());
            r.stage_need(g,"r1",&t("a","b")).unwrap();
            assert!(r.stage_need(g,"duplicate",&t("a","b")).is_err());
            assert_eq!(r.message_state(g,"r1",MessageKind::LearningNeed).unwrap().as_deref(),Some("pending"));
            assert!(r.register_neuron(g,GovernanceGrant{authorized:false,..admin},"observer1","Inspect experiential gaps","obs1").is_err());
            r.register_neuron(g,admin,"observer1","Inspect experiential gaps","obs1").unwrap();
            assert_eq!(r.neuron(g,"observer1").unwrap().unwrap().status,Status::Candidate);
            assert_eq!(r.run_observer(g,"observer1","observe:1").unwrap(),(2,1));
            r.set_neuron_enabled(g,admin,"observer1",false,"pause:1").unwrap();
            assert!(r.run_observer(g,"observer1","observe:2").is_err());
            assert!(r.recall_reference(g,false,"memory:1","a").is_err());
            r.recall_reference(g,true,"memory:1","a").unwrap();
            assert!(r.recall_reference(g,true,"memory:1","a").is_err());
            let deferred=r.query(g,"conversation:1","¿Qué puedo hacer ahora?").unwrap();
            assert!(matches!(deferred.kind,ResultKind::Deferred));
        }
        "propose"=>{
            assert_eq!(r.missions(g).unwrap().len(),1);
            assert!(r.propose_target(Grants{learning:false,..g},"r1",&t("a","b"),"source",4).is_err());
            assert!(r.propose_target(g,"wrong",&t("a","b"),"source",4).is_err());
            assert!(!r.neuron(g,"observer1").unwrap().unwrap().enabled);
            r.set_neuron_enabled(g,admin,"creator",false,"pause:creator").unwrap();
            assert!(r.propose_target(g,"r1",&t("a","b"),"source",4).is_err());
            r.set_neuron_enabled(g,admin,"creator",true,"resume:creator").unwrap();
            r.propose_target(g,"r1",&t("a","b"),"source",4).unwrap();
            assert_eq!(r.message_state(g,"r1",MessageKind::LearningNeed).unwrap().as_deref(),Some("delivered"));
            assert_eq!(r.message_state(g,"r1",MessageKind::CompetencyProposal).unwrap().as_deref(),Some("pending"));
            assert!(r.missions(g).unwrap().is_empty());
            assert_eq!(r.lesson_state(g,"r1").unwrap().as_deref(),Some("proposed"));
        }
        "assess"=>{
            let evidence=[IndependentEvidence{claim_id:"r1:hyp:0".into(),triple:t("a","b"),polarity:Polarity::Supports,reference:"independent".into()}];
            let cases=[Case{id:"direct".into(),query:t("a","b"),expected:Expected::Supported},
                Case{id:"transfer".into(),query:t("a","c"),expected:Expected::Supported},
                Case{id:"control".into(),query:t("a","d"),expected:Expected::Unknown}];
            r.set_neuron_enabled(g,admin,"trainer",false,"pause:trainer").unwrap();
            assert!(r.assess_from_trusted_adapter(g,"r1",5,&evidence,&cases).is_err());
            r.set_neuron_enabled(g,admin,"trainer",true,"resume:trainer").unwrap();
            let receipt=r.assess_from_trusted_adapter(g,"r1",5,&evidence,&cases).unwrap();
            assert!(receipt.starts_with("ImprovedExperimental:1/3/3"));
            assert!(r.assess_from_trusted_adapter(g,"r1",5,&evidence,&cases).is_err());
        }
        "verify"=>{
            assert_eq!(r.lesson_state(g,"r1").unwrap().as_deref(),Some("reviewed"));
            assert_eq!(r.message_state(g,"r1",MessageKind::CompetencyProposal).unwrap().as_deref(),Some("delivered"));
            let q=r.query(g,"post","¿a es un tipo de c?").unwrap();
            assert!(matches!(q.kind,ResultKind::Symbolic{answer:Answer::Supported(p),..} if p.len()==2));
            assert_eq!(q.model_calls,0);
            let frame=r.cognitive_frame(g,Some(&t("a","b"))).unwrap();
            assert_eq!(frame.crystal.lived.len(),3);
            assert_eq!(frame.crystal.recalled_refs.len(),3);
            assert_eq!(frame.crystal.historical_unknown,2);
            assert_eq!(frame.crystal.reviewed_lessons,1);
            assert!(frame.needs.is_empty());
            let unrelated=r.cognitive_frame(g,Some(&t("d","e"))).unwrap();
            assert_eq!(unrelated.crystal.lived.len(),3);
            assert!(unrelated.crystal.recalled_refs.is_empty());
            assert_eq!(r.neuron_audit_count(g,"observer1").unwrap(),3);
            r.set_neuron_enabled(g,admin,"observer1",true,"resume:1").unwrap();
            assert_eq!(r.run_observer(g,"observer1","observe:3").unwrap(),(3,0));
            assert_eq!(r.neuron_audit_count(g,"observer1").unwrap(),5);
            println!("CENTRAL_NEURON_GOVERNANCE_PASS candidate_observed=true suspension_enforced=true creator_trainer_gated=true audit=5 production=false");
            println!("CENTRAL_HYPOTHALAMUS_PASS lived=3 recalled=3 historical_unknown=2 reviewed=1 current_needs=0 production=false");
            assert!(r.missions(g).unwrap().is_empty());
            assert!(r.integrity(g).unwrap());
            assert!(Runtime::open(root,"lab",g).is_err());
            let mission=r.diagnostic(g).unwrap();
            assert!(mission>0);
            assert!(r.integrity(g).unwrap());
            let frame=r.cognitive_frame(g,Some(&t("a","b"))).unwrap();
            let history=&frame.history;
            assert_eq!(history.recalled_count,1);
            assert!(history.episodes.iter().any(|e|e.kind==EpisodeKind::Assessment&&e.outcome==EpisodeOutcome::Improved));
            assert!(history.episodes.iter().any(|e|e.kind==EpisodeKind::Diagnostic&&e.outcome==EpisodeOutcome::Verified));
            assert!(history.episodes.iter().any(|e|e.kind==EpisodeKind::ConversationDeferred));
            assert!(history.episodes.iter().any(|e|e.kind==EpisodeKind::NeuronOperation));
            assert!(history.relevant_keys.contains(&"memory:memory:1".into()));
            assert_eq!(history.episodes.iter().filter(|e|e.kind==EpisodeKind::Delivery&&e.outcome==EpisodeOutcome::Delivered).count(),2);
            let graph=&frame.experiential_ontology;
            assert_eq!(graph.comparisons.iter().filter(|c|c.change==Change::ResolvedGap).count(),2);
            assert!(graph.comparisons.iter().filter(|c|c.change==Change::ResolvedGap).all(|c|matches!(&c.current,Answer::Supported(proof) if !proof.is_empty())));
            assert!(graph.focus_keys.contains(&"assessment:0".into()));
            assert!(graph.edges.iter().any(|e|e.association==Association::RecalledTopic("a".into())));
            assert_eq!(graph.edges.iter().filter(|e|e.association==Association::Mission("r1".into())).count(),3);
            assert_eq!(graph.deferred_conversations.len(),1);
            assert_eq!(frame.adaptation.resolved_observations,2);
            assert_eq!(frame.adaptation.resolved_targets,1);
            assert_eq!(frame.adaptation.unsupported_targets,0);
            assert!(frame.adaptation.advice.is_empty());
            assert_eq!(frame.adaptation.pv14.get("humildad"),Some(0.5));
            println!("QUALIA_ADAPTATION_LEARNED_PASS resolved_observations=2 resolved_targets=1 advice=0 production=false");
            println!("EXPERIENTIAL_ONTOLOGY_PASS resolved_gaps=2 mission_links=3 recalled_separate=true causal_claims=0 production=false");
            println!("CRYSTAL_EXPERIENCE_PASS queries=3 assessment=1 deliveries=2 diagnostic=true recalled=1 deferred=1 production=false");
            println!("NEURAL_INTERCONNECT_PASS need_delivered=1 proposal_delivered=1 duplicate_blocked=true production=false");
            println!("UNIFIED_RUNTIME_PASS learning_reviewed=1 transfer=true diagnostic_verified=true model_calls=0 production=false");
        }
        "experience-retention"=>{
            let before=r.cognitive_frame(g,Some(&t("a","b"))).unwrap().history;
            assert_eq!(before.recalled_count,1);
            assert!(before.episodes.iter().any(|e|e.kind==EpisodeKind::Diagnostic&&e.outcome==EpisodeOutcome::Verified));
            assert!(r.withdraw_recall(g,"memory:1").unwrap());
            let frame=r.cognitive_frame(g,Some(&t("a","b"))).unwrap();
            assert!(!frame.experiential_ontology.edges.iter().any(|e|matches!(e.association,Association::RecalledTopic(_))));
            let after=frame.history;
            assert_eq!(after.recalled_count,0);
            assert_eq!(after.lived_count,before.lived_count);
            assert!(!after.relevant_keys.contains(&"memory:memory:1".into()));
            println!("CRYSTAL_RECALL_WITHDRAWAL_PASS retained=true recalled=0 lived_unchanged=true production=false");
        }
        "adapt-revoke"=>{
            assert!(r.revoke_review(g,GovernanceGrant{authorized:false,..admin},"rev1","r1:hyp:0","review:withdrawn",6).is_err());
            assert_eq!(r.revoke_review(g,admin,"rev1","r1:hyp:0","review:withdrawn",6).unwrap(),"revoked");
            // Repeat a now-unsupported formerly proven query; ordinary
            // research would be eligible by recurrence but Central blocks it.
            let q=r.query(g,"post2","¿a es un tipo de c?").unwrap();
            assert!(matches!(q.kind,ResultKind::Symbolic{answer:Answer::Unknown,..}));
            let q=r.query(g,"conversation:2","¿Qué puedo hacer después?").unwrap();
            assert!(matches!(q.kind,ResultKind::Deferred));
        }
        "adapt-verify"=>{
            assert!(r.cognitive_frame(Grants{scope:"other",..g},None).is_err());
            assert!(r.recall_reference(Grants{scope:"other",..g},true,"cross","a").is_err());
            let frame=r.cognitive_frame(g,Some(&t("a","c"))).unwrap();
            assert_eq!(frame.adaptation.resolved_observations,0);
            assert_eq!(frame.adaptation.unsupported_targets,2);
            assert_eq!(frame.adaptation.advice.len(),2);
            assert_eq!(frame.adaptation.advice[0].action,AdaptiveAction::ReviewKnowledge);
            assert_eq!(frame.adaptation.advice[0].target,AdaptiveTarget::Knowledge(t("a","c")));
            assert_eq!(frame.adaptation.advice[1].action,AdaptiveAction::ImproveInterpretation);
            assert!(frame.adaptation.pv14.get("humildad").unwrap()>0.5);
            assert!(frame.needs.iter().any(|m|m.target==triade_core::ontology_qualia::Target::Query(t("a","c"))));
            assert!(!r.missions(g).unwrap().iter().any(|m|m.target==triade_core::ontology_qualia::Target::Query(t("a","c"))));
            assert!(r.stage_need(g,"repeat",&t("a","c"),).is_err());
            let again=r.cognitive_frame(g,Some(&t("a","c"))).unwrap();
            assert_eq!(again.adaptation.advice,frame.adaptation.advice);
            assert_eq!(again.adaptation.pv14.get("humildad"),frame.adaptation.pv14.get("humildad"));
            assert!(r.integrity(g).unwrap());
            println!("COGNITIVE_CYCLE_PASS retained=true scope_denied=true review_gate=true deterministic=true integrity=true production=false");
            println!("QUALIA_ADAPTATION_REVIEW_PASS knowledge_review=1 interpreter_need=1 ordinary_research_blocked=true deterministic=true production=false");
        }
        "interrupt"=>{
            // Separate fresh fixture; abort after durable intent by supplying
            // an invalid ontology timestamp. Never mark effect delivered.
            assert!(r.propose_target(g,"r1",&t("a","b"),"source",1).is_err());
            assert_eq!(r.message_state(g,"r1",MessageKind::LearningNeed).unwrap().as_deref(),Some("delivering"));
            std::process::exit(77);
        }
        "recover"=>{
            assert_eq!(r.message_state(g,"r1",MessageKind::LearningNeed).unwrap().as_deref(),Some("uncertain"));
            assert_eq!(r.lesson_state(g,"r1").unwrap().as_deref(),Some("uncertain"));
            assert!(r.propose_target(g,"r1",&t("a","b"),"source",4).is_err());
            assert!(r.cognitive_frame(g,None).unwrap().history.episodes.iter().any(|e|e.kind==EpisodeKind::Delivery&&e.outcome==EpisodeOutcome::Uncertain));
            assert_eq!(r.cognitive_frame(g,None).unwrap().experiential_ontology.uncertain_deliveries.len(),1);
            let frame=r.cognitive_frame(g,None).unwrap();
            assert_eq!(frame.adaptation.advice[0].action,AdaptiveAction::ReconcileDelivery);
            assert_eq!(frame.adaptation.advice[0].target,AdaptiveTarget::Mission("r1".into()));
            assert!(frame.adaptation.pv14.get("paciencia").unwrap()>0.5);
            println!("QUALIA_ADAPTATION_RECOVERY_PASS reconcile=1 replayed=0 production=false");
            println!("NEURAL_RECOVERY_PASS uncertain=1 replayed=0 production=false");
        }
        _=>panic!("invalid phase"),
    }
}
