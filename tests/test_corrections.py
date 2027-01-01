"""Checks for the corrected scoring rules. They read stored outputs and need no network."""
from __future__ import annotations

import json
import random
import unittest
from pathlib import Path

from relational_rag_tables.multiseed import _risk_at_grid

ROOT = Path(__file__).resolve().parents[1]


class TiesTest(unittest.TestCase):
    def test_equal_uncertainty_gives_a_flat_curve(self) -> None:
        for order in ([1] * 60 + [0] * 40, [0] * 40 + [1] * 60):
            _, risk = _risk_at_grid([(0.0, c) for c in order])
            self.assertTrue(all(abs(r - 0.4) < 1e-9 for r in risk))

    def test_distinct_uncertainty_keeps_the_usual_curve(self) -> None:
        _, risk = _risk_at_grid([(0.1, 1), (0.2, 0), (0.3, 1), (0.4, 0)])
        self.assertEqual([round(r, 4) for r in risk], [0.0, 0.5, 0.3333, 0.5])


class EntityTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        try:
            from relational_rag_real import icd_kg
        except ImportError as exc:
            raise unittest.SkipTest(f"real-data dependencies missing: {exc}")
        cls.K = icd_kg
        cls.kg = [{"qid": q} for q in "AABCDE"]

    def test_all_codes_of_one_disease_count_as_the_same_entity(self) -> None:
        self.assertTrue(self.K.same_entity(self.kg, 0, 1))
        self.assertFalse(self.K.same_entity(self.kg, 0, 2))

    def test_negatives_never_contain_the_gold_entity(self) -> None:
        for s in range(50):
            neg = self.K.draw_negatives(random.Random(s), self.kg, 0, 3, exclude=[2])
            self.assertEqual(len(set(neg)), 3)
            self.assertFalse(set(neg) & {0, 1, 2})


class StoredQATest(unittest.TestCase):
    def test_question_files_and_results(self) -> None:
        for s in range(5):
            fx = ROOT / f"fixtures/icd_qa/seed_{s}"
            qs = json.loads((fx / "questions.json").read_text())
            for q in qs:
                pool = q["candidate_order"]
                self.assertEqual(len(pool), len(set(pool)))
                if q["task"] == "bad_join_backtrack":
                    self.assertNotEqual(pool[0], q["gold_join"]["rhs"])
            res = json.loads((ROOT / f"artifacts/e7/seed_{s}.json").read_text())
            log = json.loads((ROOT / f"artifacts/e7/per_question_{s}.json").read_text())
            self.assertEqual(len(log), len(qs))
            for c in res["mlp_vs"].values():
                self.assertLessEqual(c["p_two_sided"], 1.0)


if __name__ == "__main__":
    unittest.main()
