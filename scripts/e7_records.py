"""Paired, record-level E7 bootstrap. No model weights or corpus downloads required."""
import json
from collections import defaultdict
from pathlib import Path

import numpy as np

E7 = Path(__file__).resolve().parents[1] / "artifacts" / "e7"
GATES = ("verifier_mlp", "no_verifier")


def metrics(gate):
    return np.array([int(gate["correct"]),
                     int(not gate["correct"] and gate["status"] != "abstained")])


def run(draws=10000, seed=102):
    rng = np.random.default_rng(seed)
    boot, deltas = [], []
    nodes = {k: [] for k in GATES}
    for s in range(5):
        data = json.loads((E7 / f"per_question_{s}.json").read_text())
        records = defaultdict(lambda: np.zeros(3))
        for row in data:
            delta = metrics(row[GATES[0]]) - metrics(row[GATES[1]])
            records[row["record"]] += np.array([1, *delta])
        for key in GATES:
            correct = [r[key]["right_node"] for r in data
                       if r[key]["correct"] and r[key]["status"] == "completed"
                       and r[key]["right_node"] is not None]
            nodes[key].append(np.mean(correct))
        a = np.array(list(records.values()))
        deltas.append(a[:, 1:].sum(axis=0) / len(data))
        b = a[rng.integers(len(a), size=(draws, len(a)))].sum(axis=1)
        boot.append(b[:, 1:] / b[:, :1])
    return {"draws": draws, "seed": seed, "columns": ["em_pp", "wrong_pp"],
            "means": (100 * np.mean(deltas, axis=0)).tolist(),
            "ci95": np.percentile(100 * np.mean(boot, axis=0), [2.5, 97.5], axis=0).tolist(),
            "right_node_given_correct_join_answer": {k: float(np.mean(v)) for k, v in nodes.items()}}


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
