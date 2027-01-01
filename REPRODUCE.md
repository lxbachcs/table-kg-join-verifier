# Reproduction guide

Run from a disposable checkout. Some drivers write into artifacts/. The smoke test
checks file integrity. The full script regenerates the single-run experiments,
calibration and diagnostics files, excluding wall-clock fields from comparisons.
The 20-seed study is separate. Use the frozen outputs to render the reported tables.
The archives under artifacts/archive_v1 are historical comparisons only.

## Environments

The ICD ranking and end-to-end QA runs also support CPU embeddings. See the final section for the tested environment.

| Layer | Python | Install | Hardware |
|---|---|---|---|
| Synthetic core | 3.14 (tested; ≥3.10 expected) | `pip install -r requirements.txt` | CPU only |
| Real-data layer | 3.13 (MLX needs ≤3.13) | `pip install -r requirements-real.txt` | Apple-silicon GPU (MPS + MLX) |

Tested synthetic versions: `numpy 2.4.6`, `scikit-learn 1.9.0`. Real-layer lower bounds are
in `requirements-real.txt`; tested versions: `mlx-lm 0.31`, `sentence-transformers 5.x`,
`faiss-cpu 1.14`, `torch` (MPS), `transformers`, `datasets 5.x`.

## Quick start (synthetic core, CPU)

```bash
python3 -m venv env && env/bin/pip install -r requirements.txt
env/bin/python -m unittest discover -s tests                       # 37 tests
env/bin/python -m relational_rag_tables.cli smoke --fixtures fixtures/smoke --out artifacts/smoke
env/bin/python -m relational_rag_tables.cli synthesize --num-accounts 600 --seed 7 --qa-join-drift 0.6
env/bin/python -m relational_rag_tables.cli experiments --fixtures fixtures/synthetic --ensemble-k 5 --seed 0
env/bin/python -m relational_rag_tables.calibration --fixtures fixtures/synthetic --seed 0
env/bin/python -m relational_rag_tables.diagnostics  --fixtures fixtures/synthetic --seed 0
```

## Real-data models and datasets

The artifact contains no persistent trained verifier checkpoint files. The
small MLP/ensemble verifier is trained from the fixtures by the reproduction
scripts. Heavy upstream benchmark corpora are not redistributed here; download them separately. Put BIRD dev.json and dev_databases/ under
data/bird/dev_20240627/. Put HybridQA dev.json and train.json under data/hybridqa/
and tables_tok/ and request_tok/ under data/hybridqa/WikiTables-WithLinks-master/.
The original SQL generations used the initial extractor. For alias-corrected BIRD
component results use annotation/recompute_bird_protocol_impact.py and its
protocol_correction_impact.json, including the corrected theory inputs. The BIRD
field in artifacts/theory_check.json belongs to the earlier extraction.

| Component | Identifier | Source |
|---|---|---|
| Sentence embedding | [`BAAI/bge-small-en-v1.5`](https://huggingface.co/BAAI/bge-small-en-v1.5) | sentence-transformers |
| Local SQL coder (main) | [`Qwen2.5-Coder-7B-Instruct`](https://huggingface.co/Qwen/Qwen2.5-Coder-7B-Instruct) (4-bit, MLX) | MLX community |
| Local SQL coder (scale check) | [`Qwen2.5-Coder-14B-Instruct`](https://huggingface.co/Qwen/Qwen2.5-Coder-14B-Instruct) (4-bit, MLX) | MLX community |
| Cross-encoder | [`cross-encoder/ms-marco-MiniLM-L-6-v2`](https://huggingface.co/cross-encoder/ms-marco-MiniLM-L-6-v2) | HuggingFace |
| BIRD | text-to-SQL dev (95 DBs) | BIRD benchmark download |
| HybridQA | WikiTables-WithLinks dev | HybridQA repo |
| ICD-10-CM codes | billable codes + descriptions | public ICD-10 mirror |
| Wikidata diseases | P494 (ICD-10), P493 (ICD-9) | Wikidata SPARQL endpoint |

Real-data runs are **seeded but not bit-identical** across hardware (pretrained embeddings +
local LLM decoding). Reported real numbers are single-seed point estimates except the
five-seed heterogeneous mean. Approximate runtimes (Apple-silicon laptop): `run_bird` ~15 s,
`run_icd_*` seconds, `run_hybridqa` ~3 min, `finetune_ce` ~3 min, `run_bird_sql ablation 800`
~20–40 min (800 local-LLM SQL generations), `ablation 1534` ~1 h.

## Result-to-command map

Synthetic (deterministic; output JSON under `artifacts/`):

| Paper item | Command | Output | Status |
|---|---|---|---|
| QA-by-task, discrimination, selective, K-sweep | `cli experiments` | `experiments/results.json` | deterministic |
| ECE, system selective prediction, faithfulness, retrieval noise, cost-aware utility, conformal selective prediction | `calibration` | `calibration/results.json` | deterministic |
| Threshold, compute-matched uncertainty, KG incompleteness, efficiency, gating cost, feature ablation, Fellegi–Sunter baseline, composite-key join | `diagnostics` | `diagnostics/results.json` | deterministic |
| Scalability stress test | `diagnostics.scalability` | `scalability/results.json` | wall-clock (latency varies) |

Real-data (seed shown; output under `artifacts/`):

| Paper item | Command | Output | Seed/status |
|---|---|---|---|
| ICD-10 hierarchy join | `run_icd_kg` | `icd_kg/results.json` | seed 0 |
| ICD OCR-corruption sweep | `run_icd_kg` (vary `corrupt_frac`) | `icd_kg/results_corrupt.json` | seed 0 |
| ICD feature ablation / failure analysis | `run_icd_kg.feature_ablation` / `.failure_analysis` | (stdout) | seed 0 |
| ICD lightweight structural context | `run_icd_kg.structural_context` | `icd_kg/results_struct.json` | seed 0, controlled split |
| ICD consolidated baselines (canon, Jaro–Winkler, TF-IDF) | `run_icd_kg.baselines` | `icd_kg/results_baselines.json` | seed 0 |
| ICD threshold sensitivity, leakage, regime detector, retrieval noise | `run_icd_kg.threshold_sensitivity` / `.leakage` / `.regime_detector` / `.retrieval_noise` | `icd_kg/results_sensitivity.json` | seed 0 |
| FAISS ANN scalability (exact vs IVF, 10⁴–10⁶) | `run_icd_kg.ann_scalability` | `icd_kg/results_sensitivity.json` | needs faiss-cpu |
| Cross-vocabulary join | `run_icd_xvocab` | `icd_kg/results_xvocab.json` | seed 0 |
| Heterogeneous drift (5-seed) | `run_icd_hetero` seeds 0–4 | `icd_kg/results_hetero_seed{0..4}.json`, `results_hetero_aggregate.json` | 5-seed mean, paired bootstrap |
| ICD cross-encoder | `run_icd_ce` | `icd_kg/results_ce.json` | seed 0 |
| BIRD value linking + ECE + failure | `run_bird` | `bird/results.json` | seed 0 |
| BIRD/HybridQA cross-encoder | `finetune_ce` | `crossencoder/results.json` | single run |
| HybridQA retrieval/rerank | `run_hybridqa` | `hybridqa/results.json` | seed 0 |
| End-to-end EX ablation | `run_bird_sql ablation 800` (then `1534`) | `bird_sql/*.json` | single run |
| Schema-linker comparison | `run_bird_sql slink 800` | `bird_sql/prune_*.json` | single run |

## Provenance

`artifacts/manifest.json` lists the SHA256 and byte size of every stored result JSON.
Transient outputs under `artifacts/smoke/` are intentionally excluded: the smoke run
rewrites them on every invocation, so they are not provenance-tracked (the regeneration
command below filters any path containing `smoke`). Manifest keys are repo-relative
(they include the leading `artifacts/`), so verify with `pathlib.Path(key)` directly.
Regenerate it with:

```bash
python3 -c "import hashlib,json,pathlib;root=pathlib.Path('artifacts');print(json.dumps({str(f):{'sha256':hashlib.sha256(f.read_bytes()).hexdigest(),'bytes':len(f.read_bytes())} for f in sorted(root.rglob('*.json')) if f.name!='manifest.json' and 'smoke' not in f.parts}, indent=2))" > artifacts/manifest.json
```

## Multi-seed and end-to-end experiments

The numbers of these experiments are produced by the drivers below and rendered into the
manuscript by `scripts/render_tables.py` (which writes LaTeX rows/macros from the JSON
outputs). The E1 generations were run on a CUDA server with vLLM 0.7.3 and the official
`Qwen/Qwen2.5-Coder-7B-Instruct-AWQ`; embeddings use `BAAI/bge-small-en-v1.5`.

| Paper item | Command | Output |
|---|---|---|
| 20-seed synthetic study, risk–coverage curves, AURC, validation thresholds (E2) | `python -m relational_rag_tables.multiseed --seeds 20 --workers 20` | `artifacts/multiseed/{seed_*,aggregate}.json` |
| Theorem 1–2 numerical check (E3) | `python -m relational_rag_tables.theory_check` | `artifacts/theory_check.json` |
| Verifier-isolated end-to-end BIRD ablation (E1) | `python -m relational_rag_real.run_e1 --configs all --n 1534`; then `python scripts/analyze_e1.py artifacts/e1` | `artifacts/e1/*.json`, `artifacts/e1/analysis.json` |
| Regime-aware joint matcher, BIRD + HybridQA (E4) | `python -m relational_rag_real.run_e4_joint --seeds 0,1,2` | `artifacts/e4/results.json` |
| Tuned rule cascades vs verifier, heterogeneous ICD (E5) | `python -m relational_rag_real.run_e5_cascade --seeds 0,1,2,3,4` | `artifacts/icd_kg/results_e5_cascade.json` |
| Label protocol, audit samples, label-noise sensitivity (E6) | `python -m relational_rag_real.run_e6_labelnoise` | `artifacts/e6/results.json`, `annotation_sample_*.csv` |
| End-to-end QA on the real ICD-10 + Wikidata table+KG (E7) | `python -m relational_rag_real.run_e7_icd_qa --seeds 0,1,2,3,4` | `artifacts/e7/results.json`, `fixtures/icd_qa/seed_*` |

The Wikidata relations used by E7 (`data/icd_kg/wikidata_icd_relations.json`,
`wikidata_icd_parent_relations.json`) were fetched from the public SPARQL endpoint on
2026-09-09 and are committed so the benchmark is reproducible offline.

## Corrections to the first release

The outputs of the first release are kept in `artifacts/archive_v1/`. The current outputs differ for these reasons.

| Correction | Code | Affected outputs |
|---|---|---|
| 66 of the 507 Wikidata diseases carry several ICD-10 codes (590 code entries). The first release accepted only one of these codes and could draw another as a training negative. A prediction now counts as correct when it names the right disease. | `icd_kg.py`, all ICD drivers, `run_e7_icd_qa.py` | `icd_kg/`, `e7/`, the ICD part of `e6/`, `fixtures/icd_qa/` |
| Selective-prediction curves average over the order of cases with equal uncertainty. This changes exact matching, whose pairs are all tied. | `relational_rag_tables/multiseed.py` | `multiseed/` |
| Utility at reduced coverage uses a coverage chosen on the other 19 seeds. | `multiseed.py` | `multiseed/aggregate.json` |
| The QA wrong-answer ratio counts false refusals only once. | `theory_check.py` | `theory_check.json` |
| Two-sided bootstrap p-values are capped at 1. | `run_e7_icd_qa.py`, `scripts/analyze_e1.py` | `e7/`, `e1/` |

The multiseed driver computes class-probability ECE and the join-only curve
in the same pass. To check one archived seed independently, run
    python scripts/recompute_selective.py --seed 0 --out /tmp/selective-check
The recompute_check field records differences from the input version.
Render the frozen tables from the repo root with
    python scripts/render_tables.py artifacts
This writes scripts/generated/. Move these temporary TeX outputs outside the
artifact before checking release hygiene. To reproduce the paired record bootstrap
and node-identity analysis, run python scripts/e7_records.py.

**Inputs of the ICD study.** The first release did not include three input files. `icd10.csv`,
`wikidata_icd.json` and `wikidata_icd9_icd10.json` in `data/icd_kg/` were rebuilt from a public ICD-10
code list and Wikidata. With the first-release code, they reproduce all five first-release question sets
byte for byte. The corrected ICD runs used CPU embeddings (`EMBED_DEVICE=cpu`), `torch 2.16` and
`scikit-learn 1.10`.

For CPU ICD reproduction use Python 3.12, torch 2.16, scikit-learn 1.10,
sentence-transformers 6.3 and the BAAI/bge-small-en-v1.5 model. Set
EMBED_DEVICE=cpu. MLX and vLLM are not needed for the CPU ICD ranking and QA runs.
To reproduce both OCR conditions, save results_corrupt.json as results_corrupt_50.json
after calling run_icd_kg.main(corrupt_frac=0.5) and before the 1.0 run.

The ICD-9 snapshot has 307 QIDs. The original 322-row cross-vocabulary input is
unavailable. run_icd_xvocab joins the 307 identifiers to the first P494 entry per
QID in the frozen ICD-10 file, in ICD-9 file order. It samples negatives without
the gold disease or duplicate entries. The new 123-record test is a separate
sensitivity analysis. The old results are retained in archive_v1. This change is
local to the cross-vocabulary diagnostic and does not alter E7.
