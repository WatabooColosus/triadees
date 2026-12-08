"""Exercise the original mobile rule, planning and safety boundary."""

import tempfile
import unittest

from mobile_cycle import run_slice
from pv22_symbolic_route import query


class ExactRouteTests(unittest.TestCase):
    def test_supported_explicit_request(self):
        for expression, expected in (
            ("sum(range(6))", 15),
            ("len('casa')", 4),
            ("4**2", 16),
            ("17//3", 5),
        ):
            with self.subTest(expression=expression):
                receipt = query("Calcula exactamente: " + expression)
                self.assertEqual(receipt["value"], expected)
                self.assertEqual(receipt["model_calls"], 0)
                self.assertFalse(receipt["production_authorized"])

    def test_no_implicit_route(self):
        for text in (
            "4**2",
            "Explica 4**2",
            "Calcula exactamente: 4**2\n5**2",
            "Calcula exactamente: len(x)",
            "Calcula exactamente: 17//0",
        ):
            with self.subTest(text=text):
                self.assertIsNone(query(text))

    def test_real_mobile_planning_boundary(self):
        with tempfile.TemporaryDirectory() as root:
            result = run_slice(
                root,
                "Calcula exactamente: 4**2",
                None,
                experimental_exact_route=True,
            )
            self.assertEqual(result["safety"], "approved")
            self.assertEqual(result["status"], "experimental_symbolic")
            self.assertEqual(result["response"], "16")
            self.assertFalse(result["native_generation"])
            self.assertFalse(result["memory_persisted"])
            self.assertFalse(result["production_authorized"])
            self.assertFalse(result["tools_executed"])

    def test_unsupported_never_falls_back(self):
        with tempfile.TemporaryDirectory() as root:
            result = run_slice(
                root,
                "Calcula exactamente: 1+2",
                None,
                experimental_exact_route=True,
            )
            self.assertEqual(result["status"], "deferred")
            self.assertNotIn("response", result)


if __name__ == "__main__":
    unittest.main()
