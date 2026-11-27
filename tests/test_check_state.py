"""check_state.py 的回归测试。

运行:
    python -m unittest discover -s tests -v
"""

import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "scripts"))

import check_state  # noqa: E402


ROOT = pathlib.Path(__file__).resolve().parent.parent


def _load_example():
    with open(ROOT / "examples" / "liberte-000.json", "r", encoding="utf-8") as fh:
        return json.load(fh)


class TestCheckState(unittest.TestCase):
    def test_example_passes(self):
        """已确认的花瓶示例应无硬冲突。"""
        report = check_state.check_state(_load_example())
        self.assertEqual(report["errors"], [])
        self.assertEqual(report["violations"], [])

    def test_out_of_range_hard_violation(self):
        """硬约束参数低于工程下限应报冲突。"""
        state = {
            "units": "mm",
            "parameters": {
                "wall_thickness": {"value": 1.0, "kind": "user", "decision": "hard",
                                   "min": 2.0, "max": 6.0},
            },
        }
        report = check_state.check_state(state)
        self.assertTrue(any("wall_thickness" in v for v in report["violations"]))

    def test_derived_mismatch(self):
        """派生参数声明值与表达式不一致应报冲突。"""
        state = {
            "units": "mm",
            "parameters": {
                "a": {"value": 10.0, "kind": "user", "decision": "hard"},
                "b": {"value": 999.0, "kind": "derived", "decision": "delegated",
                      "expression": "a + 1"},
            },
        }
        report = check_state.check_state(state)
        self.assertTrue(any("b" in v for v in report["violations"]))

    def test_dependency_cycle(self):
        """依赖环应被检出并报冲突。"""
        state = {
            "units": "mm",
            "parameters": {
                "a": {"value": 1.0, "kind": "user", "decision": "hard"},
                "b": {"value": 2.0, "kind": "user", "decision": "hard"},
            },
            "dependencies": [
                {"derived": "a", "sources": ["b"]},
                {"derived": "b", "sources": ["a"]},
            ],
        }
        report = check_state.check_state(state)
        self.assertTrue(any("依赖环" in v for v in report["violations"]))

    def test_soft_constraint_only_warns(self):
        """软约束违反应仅为警告，不算硬冲突。"""
        state = {
            "units": "mm",
            "parameters": {
                "x": {"value": 1.0, "kind": "user", "decision": "soft"},
            },
            "constraints": [
                {"id": "soft_c", "kind": "soft", "expression": "x > 5"},
            ],
        }
        report = check_state.check_state(state)
        self.assertEqual(report["violations"], [])
        self.assertTrue(any("soft_c" in w for w in report["warnings"]))

    def test_hard_constraint_violation(self):
        """硬约束违反应报冲突。"""
        state = {
            "units": "mm",
            "parameters": {
                "x": {"value": 1.0, "kind": "user", "decision": "hard"},
            },
            "constraints": [
                {"id": "hard_c", "kind": "hard", "expression": "x >= 2.0"},
            ],
        }
        report = check_state.check_state(state)
        self.assertTrue(any("hard_c" in v for v in report["violations"]))


if __name__ == "__main__":
    unittest.main()
