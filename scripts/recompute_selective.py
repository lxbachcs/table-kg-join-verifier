"""Recompute calibration, risk--coverage and utility for the archived 20-seed study.

Regenerates each corpus and ensemble from its seed, checks the discrimination metrics
against the archived run, and replaces only the fields whose definition changed
(tie-aware AURC and curves, utility at fixed coverage). Also records class-probability ECE.

Run: python -m scripts.recompute_selective --seed 0 --src artifacts/multiseed --out artifacts/multiseed_v2
"""
import argparse, json, random, tempfile
from pathlib import Path
import sys
if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from relational_rag_tables import datagen, multiseed as M
from relational_rag_tables.benchmark import evaluate_verifier
from relational_rag_tables.calibration import _ece
from relational_rag_tables.index import build_entries
from relational_rag_tables.ingest import load_corpus
from relational_rag_tables.uncertainty import EnsembleVerifier
from relational_rag_tables.verify import ExactMatchVerifier


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, required=True); ap.add_argument("--src", default="artifacts/multiseed")
    ap.add_argument("--out", default="artifacts/multiseed_v2"); a = ap.parse_args()
    old = json.loads((Path(a.src) / f"seed_{a.seed}.json").read_text())
    with tempfile.TemporaryDirectory() as tmp:
        fx = Path(tmp) / "fx"
        M.synthesize_corpus(fx, num_accounts=old["meta"]["num_accounts"], seed=a.seed, qa_join_drift=old["meta"]["qa_join_drift"])
        corpus = load_corpus(fx); tau = float(corpus.config["tau_v"])
        ev = datagen.load_verifier_eval(fx)
        ens = EnsembleVerifier.train(datagen.load_verifier_pairs(fx), k=old["meta"]["ensemble_k"], seed=a.seed)
        vs = {"exact_match": ExactMatchVerifier(), "learned": ens.members[0], "ensemble": ens}
        rng = random.Random(a.seed + 777); check = {}
        old["class_probability_ece"] = {}
        for k, v in vs.items():
            s = [v.score(x, y) for x, y, _ in ev]; lab = [int(m) for *_, m in ev]
            e, mce, _ = _ece(s, lab)
            check[k] = [e - old["ece"][k]["ece"], evaluate_verifier(v, ev, tau_v=tau)["auroc"] - old["matrix"]["verifier_discrimination"][k]["auroc"]]
            old["class_probability_ece"][k] = M.class_ece(s, lab)
            n = M.rc_curve(M._pair_items(v, ev, tau), rng, 500)
            check[k].append(n["aurc"] - old["risk_coverage_pairs"][k]["aurc"]); old["risk_coverage_pairs"][k] = n
        joins = []
        items, nab = M._system_items(corpus, build_entries(corpus), ens, tau, int(corpus.config["top_k"]), joins=joins)
        n = M.rc_curve(items, rng, 500); n["n_abstained"] = nab
        check["system"] = [nab - old["risk_coverage_system"]["n_abstained"], n["aurc"] - old["risk_coverage_system"]["aurc"]]
        old["risk_coverage_system"] = n; old["risk_coverage_system_joins_only"] = M.rc_curve(joins, rng, 0)
        old["utility_at_coverage"] = M.utility_at_coverage(n)
    old["recompute_check"] = check
    Path(a.out).mkdir(parents=True, exist_ok=True)
    (Path(a.out) / f"seed_{a.seed}.json").write_text(json.dumps(old, indent=1)); print(a.seed, check)


if __name__ == "__main__":
    main()
