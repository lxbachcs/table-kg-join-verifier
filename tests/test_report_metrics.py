import json
import unittest
from pathlib import Path

from relational_rag_tables.diagnostics import _auroc_np
from relational_rag_tables.multiseed import class_ece


class ReportMetrics(unittest.TestCase):
    def test_auc_average_ranks(self):
        self.assertEqual(_auroc_np([0, 0, 1], [1, 0, 1]), 0.75)
        self.assertEqual(_auroc_np([1, 0, 0], [1, 0, 1]), 0.75)
        self.assertEqual(_auroc_np([1, 1], [1, 0]), 0.5)

    def test_class_ece(self):
        self.assertEqual(class_ece([0, 1], [0, 1]), 0)
        self.assertEqual(class_ece([0.1, 0.9], [0, 1]), 0.1)

    def test_icd_input_intersection(self):
        root = Path(__file__).resolve().parents[1]
        def ids(name):
            data = json.loads((root / "data" / "icd_kg" / name).read_text())
            return {r["item"]["value"] for r in data["results"]["bindings"]}
        shared = ids("wikidata_icd9_icd10.json") & ids("wikidata_icd.json")
        result = json.loads((root / "artifacts/icd_kg/results_xvocab.json").read_text())
        self.assertEqual(len(shared), result["n_diseases"])
        self.assertEqual(len(shared) - int(len(shared) * 0.6), result["test"])
