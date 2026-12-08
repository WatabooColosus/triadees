"""Canonical attention over real isolated Bodega state and goal lifecycle."""

import tempfile
import unittest
from pathlib import Path

from triade.consciousness import (
    FocusModulator,
    SalienceEngine,
    SalienceVector,
    WorkingMemory,
)
from triade.core.bodega import Bodega
from triade.core.contracts import InputPacket
from triade.core.planning_graph import PlanningGraph
from triade.db import connection_metrics, sqlite3


class CanonicalAttentionTests(unittest.TestCase):
    def test_goal_state_focus_and_working_memory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db = root / "attention.sqlite3"
            baseline = connection_metrics()["open_connections"]
            bodega = Bodega(db_path=db)
            packet = InputPacket("pvfixture", source="synthetic_lab")
            bodega.create_run(packet)
            graph = PlanningGraph(db_path=db)
            goal = graph.create_goal("pvfixture", description="pvfixture")
            engine = SalienceEngine(db_path=db)
            focus = FocusModulator(db_path=db)
            with sqlite3.connect(db) as con:
                con.execute(
                    "INSERT INTO hypothalamus_state "
                    "(run_id,mood_valence,mood_arousal,fatigue,primary_emotion) "
                    "VALUES (?,?,?,?,?)",
                    (packet.run_id, 0.8, 0.8, 0.0, "positive"),
                )
            relaxed = focus.threshold()
            active = engine.score(
                "pvfixture",
                "maintenance",
                "low",
                "low",
                "constructive",
                run_id=packet.run_id,
            )
            self.assertEqual(active.goal_salience, 1.0)
            self.assertEqual(active.novelty_salience, 0.8)
            graph.transition(goal.goal_id, "cancelled", actor="fixture", reason="test")
            inactive = engine.score(
                "pvfixture",
                "maintenance",
                "low",
                "low",
                "constructive",
                run_id=packet.run_id,
            )
            self.assertEqual(inactive.goal_salience, 0.1)
            self.assertGreater(active.relevance, inactive.relevance)
            with sqlite3.connect(db) as con:
                con.execute(
                    "INSERT INTO hypothalamus_state "
                    "(run_id,mood_valence,mood_arousal,fatigue,primary_emotion) "
                    "VALUES (?,?,?,?,?)",
                    (packet.run_id, 0.1, 0.1, 0.9, "fatigued"),
                )
            self.assertGreater(focus.threshold(), relaxed)
            self.assertTrue(focus.should_filter(0.1))
            memory = WorkingMemory(max_size=3)
            for index in range(5):
                memory.push(str(index), "fixture", SalienceVector(relevance=index / 5))
            self.assertEqual(len(memory.peek()), 3)
            self.assertEqual(
                [item.text for item in memory.get_relevant(limit=3)], ["4", "3", "2"]
            )
            memory.clear()
            self.assertEqual(memory.peek(), [])
            self.assertEqual(connection_metrics()["open_connections"], baseline)
            print("PV27_ATTENTION_PASS synthetic=true runner=false production=false")
