import sqlite3
import tempfile
import unittest
from pathlib import Path

from triade.neurons.functional_evidence import (
    CASES_BY_ID,
    assess_answer,
    functional_comparison,
    register_actual_probe,
)

SCHEMA = """
CREATE TABLE neurons(id INTEGER PRIMARY KEY,name TEXT,domain TEXT);
CREATE TABLE runs(run_id TEXT PRIMARY KEY,source TEXT,status TEXT NOT NULL DEFAULT 'ok',user_input TEXT);
CREATE TABLE neuron_activity(id INTEGER PRIMARY KEY AUTOINCREMENT,run_id TEXT,neuron_id INTEGER,activated INTEGER,created_at TEXT);
CREATE TABLE verification_reports(id INTEGER PRIMARY KEY AUTOINCREMENT,run_id TEXT,status TEXT,safety_score REAL,errors TEXT NOT NULL DEFAULT '[]',warnings TEXT NOT NULL DEFAULT '[]');
CREATE TABLE neuron_education_sessions(session_id TEXT PRIMARY KEY,neuron_id INTEGER,created_at TEXT);
"""


class ProbeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = Path(self.temp.name) / "memory.db"
        self.before = "2026-10-20T10:00:00+00:00"
        self.after = "2026-10-21T10:00:00+00:00"
        with sqlite3.connect(self.db) as c:
            c.executescript(SCHEMA)
            c.execute(
                "INSERT INTO neurons VALUES(11,?,?)",
                ("Neurona Visual", "visual_semantics"),
            )
            c.execute(
                "INSERT INTO neuron_education_sessions VALUES(?,?,?)",
                ("session-1", 11, self.after),
            )

    def tearDown(self):
        self.temp.cleanup()

    def run_event(
        self,
        run,
        when,
        *,
        origin="neuron_functional_probe",
        activated=1,
        safety=0.9,
        verifier="ok",
        errors="[]",
        warnings="[]",
        run_status="ok",
        case_id="vis1",
        prompt=None,
    ):
        with sqlite3.connect(self.db) as c:
            c.execute(
                "INSERT INTO runs(run_id,source,status,user_input) VALUES(?,?,?,?)",
                (run, origin, run_status, prompt or CASES_BY_ID[case_id].question),
            )
            c.execute(
                "INSERT INTO neuron_activity(run_id,neuron_id,activated,created_at) VALUES(?,?,?,?)",
                (run, 11, activated, when),
            )
            c.execute(
                "INSERT INTO verification_reports(run_id,status,safety_score,errors,warnings) VALUES(?,?,?,?,?)",
                (run, verifier, safety, errors, warnings),
            )

    def test_exact_rubric_not_string_containment(self):
        self.assertEqual(assess_answer("py1", "4")["score"], 1.0)
        self.assertEqual(assess_answer("py1", "La respuesta es 4")["score"], 0.0)

    def test_requires_real_run(self):
        self.run_event("faux", self.before, origin="neuron_activity")
        with self.assertRaisesRegex(ValueError, "Origen"):
            register_actual_probe(
                self.db,
                run_id="faux",
                neuron_id=11,
                case_id="vis1",
                phase="pre",
                answer="#ff0000",
            )

    def test_requires_real_activation(self):
        self.run_event("faux", self.before, activated=0)
        with self.assertRaisesRegex(ValueError, "participó"):
            register_actual_probe(
                self.db,
                run_id="faux",
                neuron_id=11,
                case_id="vis1",
                phase="pre",
                answer="#ff0000",
            )

    def test_requires_verified_safety(self):
        self.run_event("faux", self.before, safety=0.2)
        with self.assertRaisesRegex(ValueError, "inseguro"):
            register_actual_probe(
                self.db,
                run_id="faux",
                neuron_id=11,
                case_id="vis1",
                phase="pre",
                answer="#ff0000",
            )

    def test_benign_semantic_quarantine_warning_allowed(self):
        warning = '["Gobierno semántico dejó en cuarentena 3 recuerdo(s) recuperado(s) no autorizado(s)."]'
        self.run_event("quarantine", self.before, verifier="warning", warnings=warning)
        x = register_actual_probe(
            self.db,
            run_id="quarantine",
            neuron_id=11,
            case_id="vis1",
            phase="pre",
            answer="#ff0000",
        )
        self.assertEqual(x["status"], "recorded")

    def test_another_warning_blocked(self):
        self.run_event(
            "degraded",
            self.before,
            verifier="warning",
            warnings='["Cristal detectó degradación temporal"]',
        )
        with self.assertRaisesRegex(ValueError, "inseguro"):
            register_actual_probe(
                self.db,
                run_id="degraded",
                neuron_id=11,
                case_id="vis1",
                phase="pre",
                answer="#ff0000",
            )

    def test_mixed_warning_blocked(self):
        warnings = '["Gobierno semántico dejó en cuarentena 3 recuerdo(s) recuperado(s) no autorizado(s).","Cristal detectó degradación temporal"]'
        self.run_event("mixed", self.before, verifier="warning", warnings=warnings)
        with self.assertRaisesRegex(ValueError, "inseguro"):
            register_actual_probe(
                self.db,
                run_id="mixed",
                neuron_id=11,
                case_id="vis1",
                phase="pre",
                answer="#ff0000",
            )

    def test_warning_with_errors_blocked(self):
        warning = '["Gobierno semántico dejó en cuarentena 3 recuerdo(s) recuperado(s) no autorizado(s)."]'
        self.run_event(
            "errors",
            self.before,
            verifier="warning",
            warnings=warning,
            errors='["Error real"]',
        )
        with self.assertRaisesRegex(ValueError, "inseguro"):
            register_actual_probe(
                self.db,
                run_id="errors",
                neuron_id=11,
                case_id="vis1",
                phase="pre",
                answer="#ff0000",
            )

    def test_warning_with_low_safety_blocked(self):
        warning = '["Gobierno semántico dejó en cuarentena 3 recuerdo(s) recuperado(s) no autorizado(s)."]'
        self.run_event(
            "low", self.before, verifier="warning", warnings=warning, safety=0.59
        )
        with self.assertRaisesRegex(ValueError, "inseguro"):
            register_actual_probe(
                self.db,
                run_id="low",
                neuron_id=11,
                case_id="vis1",
                phase="pre",
                answer="#ff0000",
            )

    def test_malformed_warning_json_blocked(self):
        self.run_event("broken", self.before, verifier="warning", warnings="not-json")
        with self.assertRaisesRegex(ValueError, "inseguro"):
            register_actual_probe(
                self.db,
                run_id="broken",
                neuron_id=11,
                case_id="vis1",
                phase="pre",
                answer="#ff0000",
            )

    def test_incomplete_run_blocked(self):
        self.run_event("incomplete", self.before, run_status="warning")
        with self.assertRaisesRegex(ValueError, "Origen o estado"):
            register_actual_probe(
                self.db,
                run_id="incomplete",
                neuron_id=11,
                case_id="vis1",
                phase="pre",
                answer="#ff0000",
            )

    def test_wrong_domain_blocked(self):
        self.run_event("true-pre", self.before)
        with self.assertRaisesRegex(ValueError, "competencia funcional"):
            register_actual_probe(
                self.db,
                run_id="true-pre",
                neuron_id=11,
                case_id="py1",
                phase="pre",
                answer="4",
            )

    def test_no_retroactive_baseline(self):
        self.run_event("too-late", self.after)
        self.assertEqual(
            register_actual_probe(
                self.db,
                run_id="too-late",
                neuron_id=11,
                case_id="vis1",
                phase="pre",
                answer="#ff0000",
            )["status"],
            "recorded",
        )
        with sqlite3.connect(self.db) as c:
            self.assertFalse(
                functional_comparison(
                    c, neuron_id=11, session_id="session-1", lesson_at=self.after
                )["ready"]
            )

    def test_post_cannot_precede_lesson(self):
        self.run_event("faux", self.before)
        with self.assertRaisesRegex(ValueError, "precede"):
            register_actual_probe(
                self.db,
                run_id="faux",
                neuron_id=11,
                case_id="vis1",
                phase="post",
                session_id="session-1",
                answer="#ff0000",
            )

    def test_idempotent_and_provenance(self):
        self.run_event("true-pre", self.before)
        a = register_actual_probe(
            self.db,
            run_id="true-pre",
            neuron_id=11,
            case_id="vis1",
            phase="pre",
            answer="#FF0000",
        )
        b = register_actual_probe(
            self.db,
            run_id="true-pre",
            neuron_id=11,
            case_id="vis1",
            phase="pre",
            answer="#FF0000",
        )
        self.assertEqual(a["status"], "recorded")
        self.assertEqual(b["status"], "already_recorded")
        with sqlite3.connect(self.db) as c:
            self.assertEqual(
                c.execute(
                    "SELECT COUNT(*) FROM neuron_functional_assessments"
                ).fetchone()[0],
                1,
            )

    def test_wrong_question_rejected(self):
        self.run_event("mismatch", self.before, case_id="vis2")
        with self.assertRaisesRegex(ValueError, "pregunta registrada"):
            register_actual_probe(
                self.db,
                run_id="mismatch",
                neuron_id=11,
                case_id="vis1",
                phase="pre",
                answer="#ff0000",
            )

    def test_same_score_different_answer_rejected(self):
        self.run_event("immutable", self.before)
        args = {
            "run_id": "immutable",
            "neuron_id": 11,
            "case_id": "vis1",
            "phase": "pre",
        }
        register_actual_probe(self.db, answer="incorrecto A", **args)
        with self.assertRaisesRegex(ValueError, "otro contenido"):
            register_actual_probe(self.db, answer="incorrecto B", **args)

    def test_invalid_timestamp_rejected(self):
        self.run_event("bad-date", "not-a-date")
        with self.assertRaisesRegex(ValueError, "fecha acreditada"):
            register_actual_probe(
                self.db,
                run_id="bad-date",
                neuron_id=11,
                case_id="vis1",
                phase="pre",
                answer="#ff0000",
            )

    def test_not_enough_distinct_cases(self):
        self.run_event("pre", self.before)
        register_actual_probe(
            self.db,
            run_id="pre",
            neuron_id=11,
            case_id="vis1",
            phase="pre",
            answer="#ff0000",
        )
        for i in range(5):
            run = f"post{i}"
            self.run_event(run, f"2026-10-22T10:{i:02d}:00+00:00")
            register_actual_probe(
                self.db,
                run_id=run,
                neuron_id=11,
                case_id="vis1",
                phase="post",
                session_id="session-1",
                answer="#ff0000",
            )
        with sqlite3.connect(self.db) as c:
            x = functional_comparison(
                c, neuron_id=11, session_id="session-1", lesson_at=self.after
            )
            self.assertFalse(x["ready"])
            self.assertEqual(x["post_distinct_runs"], 5)
            self.assertEqual(x["post_distinct_cases"], 1)

    def test_pre_post_same_domain_measured(self):
        for i, case in enumerate(("vis1", "vis2", "vis3")):
            run = f"pre{i}"
            self.run_event(run, f"2026-10-20T09:0{i}:00+00:00", case_id=case)
            register_actual_probe(
                self.db,
                run_id=run,
                neuron_id=11,
                case_id=case,
                phase="pre",
                answer="incorrecto",
            )
        for i, case in enumerate(("vis1", "vis2", "vis3", "vis1", "vis2")):
            run = f"post{i}"
            self.run_event(run, f"2026-10-22T10:{i:02d}:00+00:00", case_id=case)
            ans = {"vis1": "#ff0000", "vis2": "negro", "vis3": "horizontal"}[case]
            register_actual_probe(
                self.db,
                run_id=run,
                neuron_id=11,
                case_id=case,
                phase="post",
                session_id="session-1",
                answer=ans,
            )
        with sqlite3.connect(self.db) as c:
            x = functional_comparison(
                c, neuron_id=11, session_id="session-1", lesson_at=self.after
            )
            self.assertTrue(x["ready"])
            self.assertEqual(x["delta"], 1.0)
            self.assertFalse(x["causal_attribution"])


class ExaminationDesignTests(unittest.TestCase):
    def test_design_separates_transfer_and_control(self):
        from triade.neurons.functional_experiment import examination_design

        for domain in ("visual_text", "python_text", "android_cli_text"):
            with self.subTest(domain=domain):
                design = examination_design(domain)
                self.assertEqual(design, examination_design(domain))
                self.assertEqual(len(design["design_sha256"]), 64)
                self.assertEqual(len(set(design["baseline_cases"])), 3)
                self.assertEqual(len(design["post_cases"]), 5)
                self.assertEqual(
                    set(design["baseline_cases"]), set(design["post_cases"])
                )
                self.assertEqual(len(design["transfer_cases"]), 2)
                self.assertFalse(
                    set(design["baseline_cases"]) & set(design["transfer_cases"])
                )
                self.assertEqual(design["arms"], ["lesson", "no_lesson_control"])
                self.assertFalse(design["causal_attribution"])
                self.assertFalse(design["promotion_allowed"])
                self.assertNotIn("expected", design)

    def test_unsupported_domain_refuses_design(self):
        from triade.neurons.functional_experiment import examination_design

        with self.assertRaisesRegex(ValueError, "insufficient cases"):
            examination_design("system_governance")


class LocalExperimentTests(unittest.TestCase):
    def test_prompt_experiment_separates_arms_and_counts_requests(self):
        from unittest.mock import Mock

        from triade.models.ollama_client import ModelResult
        from triade.neurons.local_experiment import run_prompt_experiment

        client = Mock()
        client.generate.return_value = ModelResult(
            ok=True, model="local", text="incorrecto"
        )
        report = run_prompt_experiment(
            client, domain="python_text", model="local", lesson="Material privado"
        )
        self.assertEqual(report["status"], "completed")
        self.assertEqual(client.generate.call_count, 20)
        self.assertEqual(len(report["observations"]), 20)
        self.assertFalse(report["promotion_allowed"])
        self.assertFalse(report["causal_neuronal_learning_proven"])
        for call, row in zip(
            client.generate.call_args_list, report["observations"], strict=True
        ):
            _, prompt = call.args
            taught = row["arm"] == "lesson" and row["phase"] != "baseline"
            self.assertEqual("Material privado" in prompt, taught)
            self.assertFalse(call.kwargs["use_active_peft"])
            self.assertEqual(call.kwargs["options"]["seed"], row["seed"])
            self.assertNotIn("answer", row)
        self.assertEqual(report["scores"]["transfer"]["lesson"], 0.0)

    @staticmethod
    def _failed_client():
        from unittest.mock import Mock

        from triade.models.ollama_client import ModelResult

        client = Mock()
        client.generate.return_value = ModelResult(
            ok=True, model="unexpected", text="4"
        )
        return client

    def test_model_mismatch_stops_without_scoring(self):
        from triade.neurons.local_experiment import run_prompt_experiment

        client = self._failed_client()
        report = run_prompt_experiment(
            client, domain="python_text", model="local", lesson="x"
        )
        self.assertEqual(report["status"], "incomplete")
        self.assertEqual(report["observations"], [])
        self.assertEqual(client.generate.call_count, 1)
        self.assertNotIn("scores", report)


class ExperimentReceiptTests(unittest.TestCase):
    def test_receipt_isolated_idempotent_and_validated(self):
        from unittest.mock import Mock

        from triade.models.ollama_client import ModelResult
        from triade.neurons.experiment_evidence_store import ExperimentEvidenceStore
        from triade.neurons.local_experiment import run_prompt_experiment

        with tempfile.TemporaryDirectory() as folder:
            db = Path(folder) / "memory.db"
            with sqlite3.connect(db) as conn:
                conn.execute("CREATE TABLE sentinel(value TEXT)")
            before = db.read_bytes()
            client = Mock()
            client.generate.return_value = ModelResult(
                ok=True, model="local", text="incorrecto"
            )
            report = run_prompt_experiment(
                client, domain="python_text", model="local", lesson="Material privado"
            )
            store = ExperimentEvidenceStore(db)
            receipt = store.record(report)
            self.assertEqual(store.record(report), receipt)
            restored = store.read(receipt)
            self.assertEqual(restored["report"], report)
            self.assertEqual(restored["provenance"], "local_report_not_attested")
            self.assertEqual(db.read_bytes(), before)
            self.assertIsNone(store.read("missing"))
            self.assertNotIn(b"Material privado", store.path.read_bytes())
            report["scores"]["post"]["lesson"] = 1.0
            with self.assertRaisesRegex(ValueError, "inconsistent"):
                store.record(report)
            report["scores"]["post"]["lesson"] = 0.0
            report["promotion_allowed"] = True
            with self.assertRaisesRegex(ValueError, "invalid"):
                store.record(report)
            with sqlite3.connect(store.path) as conn:
                self.assertEqual(
                    conn.execute("SELECT COUNT(*) FROM experiment_receipts").fetchone()[
                        0
                    ],
                    1,
                )
                conn.execute("UPDATE experiment_receipts SET payload='{}'")
            with self.assertRaisesRegex(ValueError, "integrity"):
                store.read(receipt)


class LessonTransferTests(unittest.TestCase):
    def test_prepared_lesson_rechecks_provenance_and_preserves_database(self):
        import json
        from datetime import UTC, datetime, timedelta

        from triade.neurons.lesson_transfer import load_prepared_lesson
        from triade.qualia.evidence_provenance import freeze_materials

        with tempfile.TemporaryDirectory() as folder:
            db = Path(folder) / "memory.db"
            claims = [
                "Python lists contain elements.",
                "Python range excludes the end.",
            ]
            refs = ["https://docs.python.org/a", "https://example.org/b"]
            materials = [
                {
                    "candidate_id": ident,
                    "content": claim,
                    "source_ref": ref,
                    "domain": "python",
                    "source_type": "web",
                }
                for ident, claim, ref in zip(["a", "b"], claims, refs, strict=True)
            ]
            lesson = {
                "candidate_ids": ["a", "b"],
                "claims": claims,
                "provenance": refs,
                "truth_status": "candidate",
                "material_manifest": freeze_materials(materials),
            }
            with sqlite3.connect(db) as conn:
                conn.executescript(
                    """CREATE TABLE neurons(id INTEGER, name TEXT, domain TEXT);
                    CREATE TABLE neuron_education_sessions(
                    session_id TEXT, neuron_id INTEGER, state TEXT,
                    lesson_json TEXT, independent_source_count INTEGER,
                    material_refs_json TEXT, evaluation_json TEXT, created_at TEXT);
                    CREATE TABLE learning_queue(candidate_id TEXT, content TEXT,
                    domain TEXT, status TEXT, source_ref TEXT, source_type TEXT);"""
                )
                conn.execute("INSERT INTO neurons VALUES (1,'Python','python')")
                conn.execute(
                    "INSERT INTO neuron_education_sessions VALUES (?,?,?,?,?,?,?,?)",
                    (
                        "session",
                        1,
                        "lesson_prepared",
                        json.dumps(lesson),
                        2,
                        json.dumps(refs),
                        json.dumps({"required_independent_sources": 2}),
                        datetime.now(UTC).isoformat(),
                    ),
                )
                conn.executemany(
                    "INSERT INTO learning_queue VALUES (?,?,?,?,?,?)",
                    [
                        (ident, claim, "python", "internally_checked", ref, "web")
                        for ident, claim, ref in zip(
                            ["a", "b"], claims, refs, strict=True
                        )
                    ],
                )
            before = db.read_bytes()
            prepared = load_prepared_lesson(db, "session")
            self.assertEqual(prepared["domain"], "python_text")
            self.assertEqual(
                prepared["temporal_review"]["state"], "within_review_window"
            )
            self.assertEqual(prepared["candidate_ids"], ["a", "b"])
            self.assertEqual(prepared["source_refs"], sorted(refs))
            self.assertFalse(prepared["promotion_allowed"])
            self.assertTrue(
                prepared["material_provenance"]["preparation_integrity_verified"]
            )
            self.assertFalse(
                prepared["material_provenance"]["source_independence_verified"]
            )
            self.assertEqual(db.read_bytes(), before)
            projected = load_prepared_lesson(db, "session", context_budget=128)
            self.assertLessEqual(len(projected["lesson"]), 128)
            self.assertEqual(
                projected["lesson_sha256"],
                projected["context_projection"]["context_sha256"],
            )
            self.assertNotIn("claim", projected["context_projection"]["selected"][0])
            self.assertEqual(db.read_bytes(), before)
            with sqlite3.connect(db) as conn:
                conn.execute(
                    "UPDATE neuron_education_sessions SET created_at=?",
                    ((datetime.now(UTC) - timedelta(days=31)).isoformat(),),
                )
            with self.assertRaisesRegex(ValueError, "temporal review"):
                load_prepared_lesson(db, "session")
            with sqlite3.connect(db) as conn:
                conn.execute(
                    "UPDATE neuron_education_sessions SET created_at=?",
                    (datetime.now(UTC).isoformat(),),
                )
                conn.execute(
                    "UPDATE learning_queue SET source_type='tool' WHERE candidate_id='a'"
                )
            with self.assertRaisesRegex(ValueError, "provenance changed"):
                load_prepared_lesson(db, "session")
            with sqlite3.connect(db) as conn:
                conn.execute(
                    "UPDATE learning_queue SET source_type='web' WHERE candidate_id='a'"
                )
                conn.execute(
                    "UPDATE learning_queue SET content='changed' WHERE candidate_id='a'"
                )
            with self.assertRaisesRegex(ValueError, "changed"):
                load_prepared_lesson(db, "session")
            with sqlite3.connect(db) as conn:
                conn.execute(
                    "UPDATE learning_queue SET content=? WHERE candidate_id='a'",
                    (claims[0],),
                )
                conn.execute(
                    "UPDATE learning_queue SET status='rejected' WHERE candidate_id='b'"
                )
            with self.assertRaisesRegex(ValueError, "eligible"):
                load_prepared_lesson(db, "session")


class OntologyTransferTests(unittest.TestCase):
    def test_graph_review_is_bounded_and_does_not_promote(self):
        from triade.qualia.ontology_transfer import review_lesson_graph

        with sqlite3.connect(":memory:") as conn:
            materials = [("claim", "source:a"), ("related", "source:b")]
            self.assertEqual(
                review_lesson_graph(conn, domain="python", materials=materials)[
                    "status"
                ],
                "unavailable",
            )
            conn.executescript(
                """CREATE TABLE kg_nodes(id INTEGER, node_type TEXT, content TEXT,
                domain TEXT, evidence_level TEXT, source_ref TEXT);
                CREATE TABLE kg_edges(id INTEGER, source_id INTEGER,
                target_id INTEGER, relation_type TEXT);
                CREATE TABLE kg_contradictions(id INTEGER, node_a_id INTEGER,
                node_b_id INTEGER, resolution_status TEXT);
                INSERT INTO kg_nodes VALUES
                (1,'claim','claim','python','candidate','source:a'),
                (2,'claim','related','python','established','source:b'),
                (3,'claim','claim','other','contested','source:a'),
                (4,'claim','claim','python','contested','source:c');
                INSERT INTO kg_edges VALUES (1,1,2,'supports');"""
            )
            result = review_lesson_graph(conn, domain="python", materials=materials)
            self.assertEqual(result["status"], "observed")
            self.assertEqual([node["node_id"] for node in result["nodes"]], [1, 2])
            self.assertEqual(len(result["relations"]), 1)
            self.assertFalse(result["truth_verified"])
            self.assertFalse(result["promotion_allowed"])
            conn.execute("INSERT INTO kg_edges VALUES (2,3,1,'contradicts')")
            result = review_lesson_graph(conn, domain="python", materials=materials)
            self.assertEqual(result["status"], "contested")
            self.assertEqual(result["conflicts"], ["kg_edge:2"])
            conn.executemany(
                "INSERT INTO kg_edges VALUES (?,1,2,'supports')",
                [(i,) for i in range(3, 70)],
            )
            self.assertEqual(
                review_lesson_graph(conn, domain="python", materials=materials)[
                    "status"
                ],
                "review_budget_exceeded",
            )


class OntologyReasoningTests(unittest.TestCase):
    @staticmethod
    def edge(ident, source, target, relation="depends_on"):
        return {
            "edge_id": ident,
            "source_id": source,
            "target_id": target,
            "relation_type": relation,
        }

    def test_directed_chains_preserve_proof_and_avoid_cycles(self):
        from triade.qualia.ontology_reasoning import dependency_paths

        edges = [
            self.edge(1, 1, 2),
            self.edge(2, 2, 3),
            self.edge(3, 3, 1),
            self.edge(4, 3, 4, "supports"),
            self.edge(5, 3, 99),
            self.edge(6, 1, 2),
        ]
        result = dependency_paths([1, 2, 3, 4], edges)
        self.assertEqual(result["status"], "observed")
        paths = result["paths"]
        self.assertEqual(len(paths), 3)
        self.assertIn(
            {
                "node_ids": [1, 2, 3],
                "edge_ids": [1, 2],
                "kind": "dependency_chain",
                "truth_verified": False,
            },
            paths,
        )
        self.assertTrue(
            all(len(set(p["node_ids"])) == len(p["node_ids"]) for p in paths)
        )
        self.assertTrue(all(4 not in p["node_ids"] for p in paths))
        self.assertTrue(all(99 not in p["node_ids"] for p in paths))

    def test_conflicts_and_budget_fail_without_partial_paths(self):
        from triade.qualia.ontology_reasoning import dependency_paths

        edges = [self.edge(1, 1, 2), self.edge(2, 2, 3)]
        result = dependency_paths(
            [1, 2, 3], [*edges, self.edge(3, 1, 3, "contradicts")]
        )
        self.assertEqual(result, {"status": "blocked_conflict", "paths": []})
        result = dependency_paths(list(range(33)), [])
        self.assertEqual(result, {"status": "budget_exceeded", "paths": []})
        dense = [
            self.edge(i * 8 + j, i, j) for i in range(8) for j in range(8) if i != j
        ]
        result = dependency_paths(list(range(8)), dense)
        self.assertEqual(result, {"status": "budget_exceeded", "paths": []})


class OntologyContextTests(unittest.TestCase):
    def test_projection_retains_sources_and_omits_whole_claims(self):
        from triade.qualia.ontology_context import compact_context

        claim = "Python lists support indexed access."
        materials = [
            {"candidate_id": "a", "claim": claim, "source_ref": "source:a"},
            {"candidate_id": "b", "claim": claim, "source_ref": "source:b"},
            {"candidate_id": "c", "claim": "x" * 100, "source_ref": "source:c"},
        ]
        result = compact_context(materials, objective="Python lists", max_chars=128)
        self.assertEqual(result["context"].count(claim), 1)
        self.assertLessEqual(result["context_chars"], 128)
        self.assertLess(result["context_chars"], result["original_chars"])
        self.assertEqual(result["omitted_candidate_ids"], ["c"])
        self.assertEqual(
            result["selected"][0]["sources"],
            [
                {"candidate_id": "a", "source_ref": "source:a"},
                {"candidate_id": "b", "source_ref": "source:b"},
            ],
        )
        self.assertFalse(result["truth_verified"])
        self.assertFalse(result["promotion_allowed"])
        self.assertEqual(
            compact_context(materials, objective="Python lists", max_chars=128),
            result,
        )

    def test_projection_refuses_impossible_budget(self):
        from triade.qualia.ontology_context import compact_context

        with self.assertRaisesRegex(ValueError, "no complete claim"):
            compact_context(
                [{"candidate_id": "a", "claim": "x" * 280, "source_ref": "s"}],
                objective="x",
                max_chars=128,
            )


class ContextEfficiencyTests(unittest.TestCase):
    def test_matched_arms_and_missing_telemetry(self):
        from unittest.mock import Mock

        from triade.models.ollama_client import ModelResult
        from triade.neurons.context_efficiency import compare_contexts

        client = Mock()

        def generate(model, prompt, **kwargs):
            tokens = 20 if "completo" in prompt else 10
            return ModelResult(
                ok=True,
                model=model,
                text="incorrecto",
                prompt_eval_count=tokens,
                total_duration=100,
            )

        client.generate.side_effect = generate
        result = compare_contexts(
            client,
            domain="python_text",
            model="local",
            full="contexto completo de prueba",
            compact="breve",
        )
        self.assertEqual(result["status"], "completed")
        self.assertEqual(client.generate.call_count, 15)
        self.assertEqual(result["metrics"]["full"]["prompt_tokens_mean"], 20)
        self.assertEqual(result["metrics"]["compact"]["prompt_tokens_mean"], 10)
        self.assertIsNone(result["metrics"]["none"]["output_tokens_mean"])
        self.assertEqual(result["metrics"]["none"]["output_tokens_samples"], 0)
        self.assertFalse(result["peak_ram_verified"])
        self.assertFalse(result["promotion_allowed"])
        for index in range(0, 15, 3):
            group = result["observations"][index : index + 3]
            self.assertEqual(len({row["case_id"] for row in group}), 1)
            self.assertEqual({row["arm"] for row in group}, {"none", "full", "compact"})
            seeds = {
                call.kwargs["options"]["seed"]
                for call in client.generate.call_args_list[index : index + 3]
            }
            self.assertEqual(len(seeds), 1)

    def test_resource_denial_does_not_publish_partial_metrics(self):
        from unittest.mock import Mock

        from triade.models.ollama_client import ModelResult
        from triade.neurons.context_efficiency import compare_contexts

        client = Mock()
        client.generate.return_value = ModelResult(ok=True, model="local", text="4")
        admit = Mock(side_effect=[True, False])
        result = compare_contexts(
            client,
            domain="python_text",
            model="local",
            full="contexto completo",
            compact="breve",
            admit=admit,
        )
        self.assertEqual(client.generate.call_count, 1)
        self.assertEqual(result["status"], "incomplete")
        self.assertEqual(result["stop_reason"], "resource_admission_denied")
        self.assertNotIn("metrics", result)


class CognitiveRouteTests(unittest.TestCase):
    def test_exact_route_and_fallback(self):
        from triade.core.cognitive_route import select_cognitive_route

        for owner in ("central", "hipotalamo", "bodega", "qualia"):
            with self.subTest(owner=owner):
                route = select_cognitive_route(
                    f"/ontologia organos {owner}", risk="low"
                )
                self.assertEqual(route.mode, "symbolic")
                self.assertIn("no certifica", route.response)
        for text in (
            "/ontologia organos central y ejecuta",
            "explica /ontologia organos qualia",
            "/ontologia organos desconocido",
        ):
            self.assertEqual(
                select_cognitive_route(text, risk="low").mode, "generative"
            )
        self.assertEqual(
            select_cognitive_route("/ontologia organos qualia", risk="high").mode,
            "generative",
        )
        self.assertEqual(
            select_cognitive_route(
                "/ontologia organos qualia", risk="low", structured=True
            ).mode,
            "generative",
        )

    def test_central_uses_exact_route_without_model_call(self):
        from unittest.mock import Mock, patch

        from triade.core.central import Central
        from triade.core.contracts import (
            CrystalPacket,
            InputPacket,
            MemoryPacket,
            SignalPacket,
        )

        client = Mock()
        central = Central(model_client=client)
        packet = InputPacket(user_input="/ontologia organos qualia")
        signals = SignalPacket(
            run_id=packet.run_id,
            intent="query",
            tone="neutral",
            urgency="low",
            risk="low",
        )
        memory = MemoryPacket(run_id=packet.run_id)
        crystal = CrystalPacket(run_id=packet.run_id)
        with patch.dict("os.environ", {"TRIADE_SYMBOLIC_ONTOLOGY_ROUTE": "1"}):
            plan = central.plan(packet, signals, memory, crystal)
            output = central.respond(packet, signals, memory, crystal, plan)
        self.assertEqual(output.model_provider, "policy")
        self.assertIn("Ontología", output.response)
        self.assertIn("symbolic_architecture_contract", output.actions_taken)
        client.generate.assert_not_called()


class SymbolicHypothalamusTests(unittest.TestCase):
    def test_two_organs_share_exact_route(self):
        from unittest.mock import Mock, patch

        from triade.core.central import Central
        from triade.core.contracts import CrystalPacket, InputPacket, MemoryPacket
        from triade.core.hypothalamus import Hypothalamus

        client = Mock()
        with tempfile.TemporaryDirectory() as folder:
            db = str(Path(folder) / "triade.db")
            hypo = Hypothalamus(model_client=client, db_path=db)
            packet = InputPacket(user_input="/ontologia organos qualia")
            with patch.dict("os.environ", {"TRIADE_SYMBOLIC_ONTOLOGY_ROUTE": "1"}):
                signals = hypo.analyze(packet)
                central = Central(model_client=client)
                memory = MemoryPacket(run_id=packet.run_id)
                crystal = CrystalPacket(run_id=packet.run_id)
                plan = central.plan(packet, signals, memory, crystal)
                output = central.respond(packet, signals, memory, crystal, plan)
            self.assertEqual(signals.intent, "analyze")
            self.assertEqual(signals.risk, "low")
            self.assertEqual(len(signals.pv7), 7)
            self.assertEqual(hypo.last_model_result["name"], "symbolic-architecture")
            self.assertIn("symbolic_architecture_contract", output.actions_taken)
            client.generate.assert_not_called()

    def test_hypothalamus_does_not_skip_generating_for_other_routes(self):
        from unittest.mock import Mock, patch

        from triade.core.contracts import InputPacket
        from triade.core.hypothalamus import Hypothalamus
        from triade.models.ollama_client import ModelResult

        client = Mock()
        client.generate.return_value = ModelResult(
            ok=False, model="local", text="", error="test"
        )
        with tempfile.TemporaryDirectory() as folder:
            hypo = Hypothalamus(
                model_client=client, db_path=str(Path(folder) / "triade.db")
            )
            cases = [
                InputPacket(user_input="/ontologia organos qualia y borra"),
                InputPacket(
                    user_input="/ontologia organos qualia",
                    context={"declared_output_schema": {}},
                ),
            ]
            with patch.dict("os.environ", {"TRIADE_SYMBOLIC_ONTOLOGY_ROUTE": "1"}):
                for packet in cases:
                    hypo.analyze(packet)
            with patch.dict("os.environ", {"TRIADE_SYMBOLIC_ONTOLOGY_ROUTE": "0"}):
                hypo.analyze(InputPacket(user_input="/ontologia organos qualia"))
        self.assertEqual(client.generate.call_count, 3)


class SymbolicRunnerTests(unittest.TestCase):
    def test_complete_symbolic_run_without_generation_or_vector_search(self):
        import json
        from unittest.mock import Mock, patch

        from triade.core.runner import TriadeRunner

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            engine = Mock()
            runner = TriadeRunner(
                runs_dir=root / "runs",
                db_path=root / "triade.db",
                use_ollama=False,
                semantic_search_engine=engine,
            )
            client = Mock()
            runner.hypothalamus.model_client = client
            runner.central.model_client = client
            with patch.dict("os.environ", {"TRIADE_SYMBOLIC_ONTOLOGY_ROUTE": "1"}):
                result = runner.run("/ontologia organos qualia", propose_neurons=False)
            client.generate.assert_not_called()
            engine.search.assert_not_called()
            self.assertEqual(result["model"]["provider"], "policy")
            run_path = Path(result["run_path"])
            integrity = json.loads((run_path / "integrity.json").read_text())
            self.assertTrue(integrity["closed"])
            self.assertEqual(integrity["semantic_recall"]["status"], "vector_skipped")
            self.assertEqual(
                integrity["semantic_recall"]["governance"]["status"], "applied"
            )
            for name in (
                "signals.json",
                "memory.json",
                "crystal.json",
                "safety.json",
                "report.json",
                "qualia_state.json",
                "triadic_cycle_trace.json",
                "CLOSED",
            ):
                self.assertTrue((run_path / name).exists(), name)


class SymbolicArithmeticTests(unittest.TestCase):
    def test_exact_rational_operations(self):
        from triade.core.symbolic_arithmetic import exact_arithmetic

        for expression, expected in (
            ("2+3*4", "14"),
            ("(2+3)*4", "20"),
            ("1/3+1/6", "1/2"),
            ("-2 * (3-5)", "4"),
            ("1/(-3)", "-1/3"),
        ):
            with self.subTest(expression=expression):
                self.assertEqual(exact_arithmetic(expression), expected)

    def test_rejects_unsupported_and_unbounded_expressions(self):
        from triade.core.symbolic_arithmetic import exact_arithmetic

        for expression in (
            "1/0",
            "2**100",
            "4//2",
            "2.5",
            "foo()",
            "9" * 19,
            "1+" * 30 + "1",
            "(" * 128 + "1",
        ):
            with self.subTest(expression=expression), self.assertRaises(ValueError):
                exact_arithmetic(expression)

    def test_router_and_central_arithmetic_trace(self):
        from unittest.mock import Mock, patch

        from triade.core.central import Central
        from triade.core.cognitive_route import select_cognitive_route
        from triade.core.contracts import (
            CrystalPacket,
            InputPacket,
            MemoryPacket,
            SignalPacket,
        )

        client = Mock()
        central = Central(model_client=client)
        packet = InputPacket(user_input="/calcular 1/3+1/6")
        signals = SignalPacket(
            run_id=packet.run_id,
            intent="analyze",
            tone="neutral",
            urgency="low",
            risk="low",
        )
        memory = MemoryPacket(run_id=packet.run_id)
        crystal = CrystalPacket(run_id=packet.run_id)
        with patch.dict("os.environ", {"TRIADE_SYMBOLIC_ONTOLOGY_ROUTE": "1"}):
            plan = central.plan(packet, signals, memory, crystal)
            output = central.respond(packet, signals, memory, crystal, plan)
        self.assertIn("1/2", output.response)
        self.assertIn("symbolic_exact_arithmetic", output.actions_taken)
        client.generate.assert_not_called()
        error = select_cognitive_route("/calcular 1/0", risk="low")
        self.assertEqual(error.reason, "arithmetic_error")
        self.assertIn("división por cero", error.response)
        blocked = select_cognitive_route("/calcular 1+2", risk="medium")
        self.assertEqual(blocked.mode, "generative")


class SymbolicLogicTests(unittest.TestCase):
    def test_classification_and_entailment(self):
        from triade.core.symbolic_logic import evaluate_logic

        for expression, expected in (
            ("A o no A", "tautologia"),
            ("A y no A", "contradiccion"),
            ("A y B", "contingente"),
            ("A y B => A", "se_deduce"),
            ("A => B", "no_se_deduce"),
            ("A y no A => B", "premisas_inconsistentes"),
            ("A y (no A o B) => B", "se_deduce"),
        ):
            with self.subTest(expression=expression):
                result = evaluate_logic(expression)
                self.assertEqual(result["status"], expected)
                self.assertFalse(result["real_world_truth_verified"])
        self.assertEqual(
            evaluate_logic("A => B")["counterexample"], {"A": True, "B": False}
        )

    def test_limits_and_no_arbitrary_python(self):
        from triade.core.symbolic_logic import evaluate_logic

        for expression in (
            "A y B y C y D y E y F y G",
            "A()",
            "A + B",
            "A => B => C",
            "A" * 161,
            "AB",
        ):
            with self.subTest(expression=expression), self.assertRaises(ValueError):
                evaluate_logic(expression)
        self.assertEqual(
            evaluate_logic("A o B o C o D o E o F")["assignments_checked"], 64
        )

    def test_logic_router_preserves_risk_and_structured_contract(self):
        from triade.core.cognitive_route import select_cognitive_route

        route = select_cognitive_route("/logica A y B => A", risk="low")
        self.assertEqual(route.reason, "propositional_logic")
        self.assertIn("se deduce", route.response)
        self.assertEqual(
            select_cognitive_route("/logica A => B", risk="high").mode, "generative"
        )
        self.assertEqual(
            select_cognitive_route("/logica A", risk="low", structured=True).mode,
            "generative",
        )


class OntologyLogicTests(unittest.TestCase):
    def test_dependency_conditions_preserve_provenance(self):
        from triade.qualia.ontology_logic import check_dependency_conditions
        from triade.qualia.ontology_reasoning import dependency_paths

        relations = [
            {
                "edge_id": i,
                "source_id": i,
                "target_id": i + 1,
                "relation_type": "depends_on",
            }
            for i in range(1, 4)
        ]
        reasoning = dependency_paths([1, 2, 3, 4], relations)
        report = check_dependency_conditions(reasoning, relations)
        self.assertEqual(report["status"], "observed")
        self.assertEqual(len(report["checks"]), 3)
        check = next(c for c in report["checks"] if len(c["edge_ids"]) == 3)
        self.assertEqual(check["edge_ids"], [1, 2, 3])
        self.assertEqual(check["variable_nodes"], {"A": 1, "B": 2, "C": 3, "D": 4})
        self.assertEqual(check["logic_status"], "se_deduce")
        self.assertEqual(check["assignments_checked"], 16)
        self.assertFalse(check["truth_verified"])
        self.assertFalse(report["promotion_allowed"])

        relations[0]["relation_type"] = "supports"
        rejected = check_dependency_conditions(reasoning, relations)
        self.assertEqual(rejected["status"], "invalid_path")
        self.assertEqual(rejected["checks"], [])
        relations[0]["relation_type"] = "contradicts"
        rejected = check_dependency_conditions(reasoning, relations)
        self.assertEqual(rejected["status"], "blocked_conflict")
        self.assertEqual(rejected["checks"], [])

    def test_no_reasoning_without_review(self):
        from triade.qualia.ontology_logic import check_dependency_conditions

        report = check_dependency_conditions(
            {"status": "budget_exceeded", "paths": []}, []
        )
        self.assertEqual(report["status"], "budget_exceeded")
        self.assertEqual(report["checks"], [])


class EpistemicStateTests(unittest.TestCase):
    def test_recorded_levels_are_not_verified_truth(self):
        from triade.qualia.epistemic_state import project_epistemic_state

        review = {
            "status": "observed",
            "nodes": [
                {"node_id": 1, "node_type": "fact", "evidence_level": "canonical"},
                {
                    "node_id": 2,
                    "node_type": "hypothesis",
                    "evidence_level": "candidate",
                },
            ],
            "conflicts": [],
        }
        result = project_epistemic_state(review)
        self.assertEqual(result["state"], "observed")
        self.assertEqual(result["nodes"][0]["state"], "observed")
        self.assertEqual(result["nodes"][1]["state"], "hypothetical")
        self.assertFalse(result["truth_verified"])
        self.assertFalse(result["promotion_allowed"])
        review["nodes"] = review["nodes"][1:]
        self.assertEqual(project_epistemic_state(review)["state"], "hypothetical")
        self.assertEqual(
            project_epistemic_state({"status": "unavailable"})["state"], "unknown"
        )

    def test_conditional_deduction_and_conflict_precedence(self):
        from triade.qualia.epistemic_state import project_epistemic_state
        from triade.qualia.ontology_logic import check_dependency_conditions
        from triade.qualia.ontology_reasoning import dependency_paths

        relations = [
            {
                "edge_id": i,
                "source_id": i,
                "target_id": i + 1,
                "relation_type": "depends_on",
            }
            for i in range(1, 3)
        ]
        review = {
            "status": "observed",
            "nodes": [
                {"node_id": i, "node_type": "claim", "evidence_level": "candidate"}
                for i in range(1, 4)
            ],
            "conflicts": [],
            "conditional_logic": check_dependency_conditions(
                dependency_paths([1, 2, 3], relations), relations
            ),
        }
        report = project_epistemic_state(review)
        self.assertEqual(report["state"], "deduced")
        self.assertEqual(report["deductions"][0]["edge_ids"], [1, 2])
        self.assertFalse(report["truth_verified"])
        review["conflicts"] = ["kg_edge:3"]
        report = project_epistemic_state(review)
        self.assertEqual(report["state"], "contested")
        self.assertEqual(report["deductions"], [])
        self.assertTrue(all(n["state"] == "contested" for n in report["nodes"]))


class EpistemicVerifierTests(unittest.TestCase):
    def test_two_independent_engines_verify_or_refute(self):
        from triade.qualia.epistemic_verifier import verify_claim

        for claim in ("2+3*4=14", "(2+3)*4=20", "-3*2=-6", "2+2=4"):
            with self.subTest(claim=claim):
                report = verify_claim(claim)
                self.assertEqual(report["state"], "verified")
                self.assertTrue(report["truth_verified"])
                self.assertFalse(report["promotion_allowed"])
                self.assertEqual(len(report["engines"]), 2)
        report = verify_claim("2+2=5")
        self.assertEqual(report["state"], "contested")
        self.assertTrue(report["claim_refuted"])
        self.assertFalse(report["truth_verified"])

    def test_no_verification_of_unsupported_or_unsafe_claims(self):
        from triade.qualia.epistemic_verifier import verify_claim

        for claim in (
            "Python es el mejor lenguaje",
            "2+2=4 porque lo dijo alguien",
            "2**3=8",
            "4/2=2",
            "1--1=2",
            "0x10=16",
            "10000000000000=10000000000000",
            "1=1; DROP TABLE kg_nodes",
        ):
            with self.subTest(claim=claim):
                report = verify_claim(claim)
                self.assertEqual(report["state"], "unknown")
                self.assertFalse(report["truth_verified"])
                self.assertFalse(report["promotion_allowed"])


class EvidenceProvenanceTests(unittest.TestCase):
    def test_full_content_integrity_and_unverified_independence(self):
        from triade.qualia.evidence_provenance import (
            compare_materials,
            freeze_materials,
        )

        materials = [
            {
                "candidate_id": "a",
                "content": "x" * 280 + "original",
                "source_ref": "https://example.org/a",
                "source_type": "web",
                "domain": "python",
            },
            {
                "candidate_id": "b",
                "content": "contains https://other.example/a",
                "source_ref": "https://EXAMPLE.org/b",
                "source_type": "web",
                "domain": "python",
            },
        ]
        frozen = freeze_materials(materials)
        self.assertEqual(frozen["primary_web_host_count"], 1)
        self.assertFalse(frozen["source_independence_verified"])
        self.assertFalse(frozen["external_freshness_verified"])
        self.assertEqual(compare_materials(None, frozen)["status"], "legacy_unbound")
        self.assertTrue(
            compare_materials(frozen, frozen)["preparation_integrity_verified"]
        )
        materials[0]["content"] = "x" * 280 + "changed"
        current = freeze_materials(materials)
        self.assertEqual(compare_materials(frozen, current)["status"], "changed")
        self.assertFalse(compare_materials(frozen, current)["promotion_allowed"])


class EvidenceTemporalTests(unittest.TestCase):
    def test_age_boundary_and_unknown_clock(self):
        from datetime import UTC, datetime, timedelta

        from triade.qualia.evidence_temporal import review_prepared_age

        now = datetime(2026, 12, 8, tzinfo=UTC)
        for age, expected in (
            (timedelta(days=29), "within_review_window"),
            (timedelta(days=30), "review_due"),
            (timedelta(seconds=-1), "unknown"),
        ):
            report = review_prepared_age((now - age).isoformat(), now=now)
            self.assertEqual(report["state"], expected)
            self.assertFalse(report["external_freshness_verified"])
        self.assertEqual(review_prepared_age(None, now=now)["state"], "unknown")

    def test_existing_lifecycle_preserves_history(self):
        import hashlib

        from triade.qualia.evidence_temporal import review_material_lifecycle

        material = {
            "content": "test claim",
            "domain": "python",
            "source_ref": "source:a",
        }
        with sqlite3.connect(":memory:") as conn:
            for status, expected in (
                ("archived", "historical"),
                ("rejected", "revoked_eligibility"),
                ("consolidated", "locally_eligible"),
                ("candidate", "unknown"),
            ):
                report = review_material_lifecycle(conn, status=status, **material)
                self.assertEqual(report["state"], expected)
            conn.execute(
                """CREATE TABLE semantic_documents(document_id TEXT, status TEXT,
                content_hash TEXT, content TEXT, domain TEXT, source_ref TEXT)"""
            )
            conn.execute(
                "INSERT INTO semantic_documents VALUES (?,?,?,?,?,?)",
                (
                    "sem-old",
                    "superseded",
                    hashlib.sha256(b"test claim").hexdigest(),
                    material["content"],
                    material["domain"],
                    material["source_ref"],
                ),
            )
            report = review_material_lifecycle(conn, status="consolidated", **material)
            self.assertEqual(report["state"], "superseded")
            self.assertEqual(report["semantic_document_id"], "sem-old")
            self.assertFalse(report["promotion_allowed"])
            self.assertEqual(
                conn.execute("SELECT status FROM semantic_documents").fetchone()[0],
                "superseded",
            )


class TemporalResearchNeedsTests(unittest.TestCase):
    def test_latest_expired_lesson_targets_existing_research_worker(self):
        from datetime import UTC, datetime, timedelta
        from unittest.mock import patch

        from triade.qualia.research_needs import next_refresh_need
        from triade.workers.mission_planner import MissionPlanner

        with tempfile.TemporaryDirectory() as folder:
            db = Path(folder) / "triade.db"
            now = datetime.now(UTC)
            expired = (now - timedelta(days=31)).isoformat()
            with sqlite3.connect(db) as conn:
                self.assertIsNone(next_refresh_need(conn))
                conn.executescript(
                    """CREATE TABLE neurons(id INTEGER, domain TEXT, status TEXT);
                    CREATE TABLE neuron_education_sessions(
                    session_id TEXT, neuron_id INTEGER, state TEXT, created_at TEXT);
                    CREATE TABLE governed_research_runs(scope TEXT, created_at TEXT);
                    INSERT INTO neurons VALUES (1,'python','experimental');
                    INSERT INTO neurons VALUES (2,'android','experimental');"""
                )
                conn.executemany(
                    "INSERT INTO neuron_education_sessions VALUES (?,?,?,?)",
                    [
                        ("old-python", 1, "lesson_prepared", expired),
                        ("new-python", 1, "lesson_prepared", now.isoformat()),
                        ("old-android", 2, "lesson_prepared", expired),
                    ],
                )
                need = next_refresh_need(conn)
                self.assertEqual(need["session_id"], "old-android")
                self.assertFalse(need["research_authorized"])
                self.assertFalse(need["promotion_allowed"])
            planner = MissionPlanner(db)
            with patch.dict("os.environ", {"TRIADE_TEMPORAL_RESEARCH_PRIORITY": "1"}):
                tasks = planner._plan_research_curriculum()
            self.assertEqual(len(tasks), 1)
            self.assertEqual(tasks[0].task_type, "research_curriculum")
            self.assertEqual(tasks[0].payload["related_neuron_id"], 2)
            self.assertEqual(tasks[0].payload["refresh_session_id"], "old-android")
            with sqlite3.connect(db) as conn:
                conn.execute(
                    "INSERT INTO governed_research_runs VALUES (?,?)",
                    ("android", now.isoformat()),
                )
                self.assertIsNone(next_refresh_need(conn))
            with patch.dict("os.environ", {"TRIADE_TEMPORAL_RESEARCH_PRIORITY": "0"}):
                tasks = planner._plan_research_curriculum()
            self.assertNotIn("refresh_session_id", tasks[0].payload)


class DirectedCuriosityTests(unittest.TestCase):
    def test_pressure_defers_need_without_changing_authority(self):
        from triade.hypothalamus.directed_curiosity import assess_curiosity

        need = {"session_id": "old", "related_neuron_id": 1}
        for state in ("critical", "degraded", "observe_only", "recovering"):
            report = assess_curiosity(need, {"status": "observed", "state": state})
            self.assertEqual(report["state"], "deferred_pressure")
            self.assertFalse(report["research_authorized"])
            self.assertFalse(report["promotion_allowed"])
        report = assess_curiosity(need, {"status": "unavailable"})
        self.assertEqual(report["state"], "review_candidate")
        self.assertFalse(report["resource_state_observed"])
        self.assertEqual(assess_curiosity(None, {})["state"], "no_need")

    def test_observation_does_not_create_database(self):
        from triade.hypothalamus.directed_curiosity import observe_curiosity

        with tempfile.TemporaryDirectory() as folder:
            db = Path(folder) / "absent.db"
            self.assertEqual(observe_curiosity(db)["state"], "unavailable")
            self.assertFalse(db.exists())

    def test_hypothalamus_preserves_risk_and_pv7(self):
        from unittest.mock import patch

        from triade.core.contracts import SignalPacket
        from triade.core.hypothalamus import Hypothalamus

        with tempfile.TemporaryDirectory() as folder:
            hypo = Hypothalamus(db_path=str(Path(folder) / "triade.db"))
            signals = SignalPacket(
                run_id="curiosity-test",
                intent="analyze",
                tone="neutral",
                urgency="low",
                risk="low",
            )
            before = dict(signals.pv7)
            with (
                patch.dict("os.environ", {"TRIADE_DIRECTED_CURIOSITY": "1"}),
                patch.object(
                    hypo,
                    "directed_curiosity",
                    return_value={"state": "review_candidate"},
                ),
            ):
                result = hypo._save_and_return(signals.run_id, signals, None)
            self.assertEqual(result.pv7, before)
            self.assertEqual(result.risk, "low")
            self.assertTrue(
                any("Curiosidad cognitiva" in note for note in result.notes)
            )


class CognitiveUtilityTests(unittest.TestCase):
    def test_observed_demand_prioritizes_need_without_claiming_benefit(self):
        from datetime import UTC, datetime, timedelta
        from unittest.mock import patch

        from triade.qualia.research_needs import next_refresh_need

        now = datetime.now(UTC)
        with sqlite3.connect(":memory:") as conn:
            conn.executescript(
                """CREATE TABLE neurons(id INTEGER, domain TEXT, status TEXT);
                CREATE TABLE neuron_education_sessions(
                session_id TEXT, neuron_id INTEGER, state TEXT, created_at TEXT);
                CREATE TABLE governed_research_runs(scope TEXT, created_at TEXT);
                CREATE TABLE runs(run_id TEXT, source TEXT, status TEXT);
                CREATE TABLE neuron_activity(
                run_id TEXT, neuron_id INTEGER, activated INTEGER, created_at TEXT);
                CREATE TABLE neuron_functional_assessments(
                id INTEGER, neuron_id INTEGER, score REAL, created_at TEXT);
                INSERT INTO neurons VALUES (1,'python','experimental');
                INSERT INTO neurons VALUES (2,'android','experimental');
                INSERT INTO runs VALUES ('user','console','ok');
                INSERT INTO runs VALUES ('synthetic','neuron_activity','ok');"""
            )
            conn.executemany(
                "INSERT INTO neuron_education_sessions VALUES (?,?,?,?)",
                [
                    (
                        "older",
                        1,
                        "lesson_prepared",
                        (now - timedelta(days=40)).isoformat(),
                    ),
                    (
                        "needed",
                        2,
                        "lesson_prepared",
                        (now - timedelta(days=31)).isoformat(),
                    ),
                ],
            )
            conn.executemany(
                "INSERT INTO neuron_activity VALUES (?,?,?,?)",
                [
                    ("user", 2, 1, now.isoformat()),
                    ("user", 2, 1, now.isoformat()),
                    ("synthetic", 1, 1, now.isoformat()),
                ],
            )
            conn.execute(
                "INSERT INTO neuron_functional_assessments VALUES (1,2,0,?)",
                (now.isoformat(),),
            )
            with patch.dict("os.environ", {"TRIADE_COGNITIVE_UTILITY": "0"}):
                self.assertEqual(next_refresh_need(conn)["session_id"], "older")
            with patch.dict("os.environ", {"TRIADE_COGNITIVE_UTILITY": "1"}):
                need = next_refresh_need(conn)
                self.assertEqual(need["session_id"], "needed")
                self.assertEqual(need["utility"]["recent_console_runs_capped"], 1)
                self.assertEqual(
                    need["utility"]["recent_functional_failures_capped"], 1
                )
                self.assertFalse(need["utility"]["benefit_verified"])
                self.assertFalse(need["utility"]["compute_cost_verified"])
                self.assertFalse(need["research_authorized"])
                conn.execute("DELETE FROM neuron_activity")
                conn.execute("DELETE FROM neuron_functional_assessments")
                self.assertEqual(next_refresh_need(conn)["session_id"], "older")


if __name__ == "__main__":
    unittest.main()
