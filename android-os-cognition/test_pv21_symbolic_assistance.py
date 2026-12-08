"""Exact arithmetic, independent keys and negative AST scope controls."""

import unittest

from pv21_symbolic_assistance import resolve


class SymbolicAssistanceTests(unittest.TestCase):
    def test_observed_cases(self):
        for expression, expected in (
            ("sum(range(6))", 15),
            ("len('casa')", 4),
            ("4**2", 16),
            ("17//3", 5),
        ):
            with self.subTest(expression=expression):
                result = resolve(expression)
                self.assertEqual(result["value"], expected)
                self.assertEqual(result["model_calls"], 0)
                self.assertFalse(result["arbitrary_code_executed"])
                self.assertFalse(result["production_authorized"])

    def test_new_inputs(self):
        for expression, expected in (
            ("sum(range(11))", 55),
            ("sum(range(0))", 0),
            ("len('árbol')", 5),
            ("len('')", 0),
            ("7**3", 343),
            ("23//4", 5),
        ):
            with self.subTest(expression=expression):
                self.assertEqual(resolve(expression)["value"], expected)

    def test_unsupported_syntax_and_bounds(self):
        for expression in (
            "1+2",
            "2**999999",
            "1000001//2",
            "17//0",
            "True**2",
            "sum(range(1000001))",
            "sum(range(1, 6))",
            "len([1,2])",
            "len(x)",
            "len('a', 'b')",
            "len(s='a')",
            "obj.len('a')",
            "len('a').__class__",
            "open('example')",
            "x = 2",
            "a" * 129,
        ):
            with self.subTest(expression=expression):
                self.assertEqual(resolve(expression), {"status": "unsupported"})


if __name__ == "__main__":
    unittest.main()
