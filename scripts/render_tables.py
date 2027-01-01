"""Render the paper's generated tables and figures as LaTeX snippets from the harness JSON outputs.

Reads the result files under artifacts/ (or the directory given as the first argument) and writes generated/*.tex.
The annotation folder must be adjacent to the artifact results folder.

Run: python3 render_tables.py [artifacts_dir]
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ART = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1] / "artifacts"
OUT = Path(__file__).resolve().parent / "generated"
AUDIT = ART.resolve().parent / "annotation" / "protocol_correction_impact.json"
OUT.mkdir(exist_ok=True)


def J(rel):
    return json.loads((ART / rel).read_text())


def pm(mean, sd, d=3):
    """Text-mode cell: 0.862$\\pm$0.016 (used inside tabular rows)."""
    return f"\\msd{{{mean:.{d}f}}}{{{sd:.{d}f}}}"


def pmm(mean, sd, d=3):
    """Mode-safe macro body: works in text and inside math."""
    return f"\\msd{{{mean:.{d}f}}}{{{sd:.{d}f}}}"


def w(name, text):
    (OUT / name).write_text(text, encoding="utf-8")
    print("wrote", OUT / name)


# ------------------------------------------------------------------ E2: multi-seed
agg = J("multiseed/aggregate.json")
S = agg["scalars"]

from statistics import mean as _mean, stdev as _stdev
_seeds = [J(f"multiseed/seed_{s}.json") for s in agg["seeds"]]
_ROOT = {"ece": "ece", "risk_coverage_pairs": "risk_coverage_pairs"}

def sc(key):
    """Mean and sd from the per-seed values, which avoids rounding an already rounded mean."""
    def get(d):
        parts = key.split("/")
        for p in parts:
            d = d[p]
        return d
    v = [get(d) for d in _seeds]
    return _mean(v), _stdev(v)

metrics = ("accuracy", "precision", "recall", "f1", "auroc", "brier")
disc = [(name, [sc(f"matrix/verifier_discrimination/{key}/{m}") for m in metrics])
        for name, key in (("Exact match", "exact_match"), ("Learned", "learned"), ("Ensemble", "ensemble"))]
best = [min(range(3), key=lambda i: disc[i][1][j][0]) if m == "brier" else max(range(3), key=lambda i: disc[i][1][j][0])
        for j, m in enumerate(metrics)]  # bold the best value per column (Brier: lower is better)
rows = []
for i, (name, vals) in enumerate(disc):
    cells = [pm(*v) for v in vals]
    cells = [f"\\textbf{{{c}}}" if best[j] == i else c for j, c in enumerate(cells)]
    rows.append(f"{name} & " + " & ".join(cells) + " \\\\")
w("tab_disc_rows.tex", "\n".join(rows) + "\n")

rows = []
for name, key in (("Exact", "exact_match"), ("Learned", "learned"), ("\\textbf{Ensemble}", "ensemble")):
    e, es = sc(f"ece/{key}/ece"); m, ms = sc(f"ece/{key}/mce"); a, as_ = sc(f"risk_coverage_pairs/{key}/aurc")
    rows.append(f"Synthetic & {name} & {pm(e, es)} & {pm(m, ms)} & {pm(a, as_)} \\\\")
w("tab_cal_rows.tex", "\n".join(rows) + "\n")

cov = ["1.0", "0.9", "0.8", "0.7", "0.5"]
acc = [sc(f"risk_coverage_pairs/ensemble/accuracy_at/{c}") for c in cov]
sysacc = [sc(f"risk_coverage_system/accuracy_at/{c}") for c in cov]
w("tab_sel_rows.tex",
  "Pairs (ensemble) & " + " & ".join(pm(a, s) for a, s in acc) + " \\\\\n" +
  "System (answered) & " + " & ".join(pm(a, s) for a, s in sysacc) + " \\\\\n")

qa = {}
for key in ("exact_match", "no_verifier", "learned", "ensemble", "oracle"):
    qa[key] = {"em": sc(f"matrix/qa_by_verifier/{key}/em"),
               "abst": S[f"matrix/qa_by_verifier/{key}/abstentions"]["mean"],
               "task": {t: S[f"matrix/qa_by_verifier/{key}/by_task/{t}/em"]["mean"]
                        for t in ("single_table_lookup", "table_kg_join", "multi_hop_traverse", "bad_join_backtrack", "abstain")}}
rows = []
for name, key in (("Exact-match", "exact_match"), ("No verifier", "no_verifier"), ("Learned", "learned"), ("Deep ensemble", "ensemble"), ("Oracle (UB)", "oracle")):
    t = qa[key]["task"]
    rows.append(f"{name} & {t['single_table_lookup']:.2f} & {t['table_kg_join']:.2f} & {t['multi_hop_traverse']:.2f} & {t['bad_join_backtrack']:.2f} & {t['abstain']:.2f} & {pm(*qa[key]['em'])} & {qa[key]['abst']:.0f} \\\\")
w("tab_qa_rows.tex", "\n".join(rows) + "\n")

# thresholds / risk targets
tv = sc("validation_thresholds/tau_v/tau_v_selected")
f1s = sc("validation_thresholds/tau_v/test_at_selected/f1"); f15 = sc("validation_thresholds/tau_v/test_at_0.5/f1")
rt = agg["risk_targets"]
rows = [f"{a} & \\msd{{{rt[a]['test_coverage']['mean']:.3f}}}{{{rt[a]['test_coverage']['sd']:.3f}}} & \\msd{{{rt[a]['test_risk']['mean']:.3f}}}{{{rt[a]['test_risk']['sd']:.3f}}} & {rt[a]['risk_held_frac']*20:.0f}/20 \\\\"
        for a in ("0.02", "0.05", "0.1")]
w("tab_risktargets_rows.tex", "\n".join(rows) + "\n")
held = [x["utility"] for x in agg["held_out_utility_lambda_5"]]
assert {x["coverage"] for x in agg["held_out_utility_lambda_5"]} == {0.6}
# merged left|right block for the full-width calibration/selection table
cal_rows = (OUT / "tab_cal_rows.tex").read_text().rstrip("\n").split("\n")
corrected = json.loads(AUDIT.read_text())
ece = corrected["seed_0"]["verifier_ece"]
cal_rows.append(f"BIRD & Ensemble & {ece:.3f} & --- & --- \\\\")
risk_rows = [r for r in rows] + ["& & & \\\\"] * (len(cal_rows) - len(rows))
w("tab_cal_sel_rows.tex", "\n".join(f"{c[:-2].rstrip()} & {r}" for c, r in zip(cal_rows, risk_rows)) + "\n")
w("macros_e2.tex", "\n".join([
    f"\\newcommand{{\\tauSel}}{{\\msd{{{tv[0]:.2f}}}{{{tv[1]:.2f}}}}}",
    f"\\newcommand{{\\fOneSel}}{{\\msd{{{f1s[0]:.3f}}}{{{f1s[1]:.3f}}}}}",
    f"\\newcommand{{\\fOneFixed}}{{\\msd{{{f15[0]:.3f}}}{{{f15[1]:.3f}}}}}",
    f"\\newcommand{{\\emEns}}{{{pmm(*sc('matrix/qa_by_verifier/ensemble/em'))}}}",
    f"\\newcommand{{\\emExact}}{{{pmm(*sc('matrix/qa_by_verifier/exact_match/em'))}}}",
    f"\\newcommand{{\\emLearned}}{{{pmm(*sc('matrix/qa_by_verifier/learned/em'))}}}",
    f"\\newcommand{{\\emNoVer}}{{{pmm(*sc('matrix/qa_by_verifier/no_verifier/em'))}}}",
    f"\\newcommand{{\\aurocEns}}{{{pmm(*sc('matrix/verifier_discrimination/ensemble/auroc'))}}}",
    f"\\newcommand{{\\aurocLearned}}{{{pmm(*sc('matrix/verifier_discrimination/learned/auroc'))}}}",
    f"\\newcommand{{\\eceEns}}{{{pmm(*sc('ece/ensemble/ece'))}}}",
    f"\\newcommand{{\\eceLearned}}{{{pmm(*sc('ece/learned/ece'))}}}",
    f"\\newcommand{{\\aurcEns}}{{{pmm(*sc('risk_coverage_pairs/ensemble/aurc'))}}}",
    f"\\newcommand{{\\aurcLearned}}{{{pmm(*sc('risk_coverage_pairs/learned/aurc'))}}}",
    f"\\newcommand{{\\aurcExact}}{{{pmm(*sc('risk_coverage_pairs/exact_match/aurc'))}}}",
    f"\\newcommand{{\\aurcSys}}{{{pmm(*sc('risk_coverage_system/aurc'))}}}",
    f"\\newcommand{{\\utilFiveBest}}{{{pmm(_mean(held), _stdev(held))}}}",
    f"\\newcommand{{\\utilFiveFull}}{{{pmm(*sc('cost_aware_utility/lambda_5/full_utility'))}}}",
    f"\\newcommand{{\\classEceEns}}{{{pmm(*sc('class_probability_ece/ensemble'))}}}",
    f"\\newcommand{{\\classEceLearned}}{{{pmm(*sc('class_probability_ece/learned'))}}}",
]) + "\n")

# risk-coverage figure coordinates (mean curve + 95% CI band across seeds)
curves = agg["curves_mean"]
def coords(fam, key="risk_mean"):
    return " ".join(f"({p['coverage']},{100 * (1 - p[key]):.2f})" for p in curves[fam])
def band(fam):
    lo = " ".join(f"({p['coverage']},{100 * (1 - p['risk_ci95'][1]):.2f})" for p in curves[fam])
    hi = " ".join(f"({p['coverage']},{100 * (1 - p['risk_ci95'][0]):.2f})" for p in reversed(curves[fam]))
    return lo + " " + hi
fig = r"""\begin{figure}[htbp]
\centering
\begin{tikzpicture}
\begin{axis}[
  width=0.94\columnwidth, height=5.45cm,
  axis lines=left, axis line style={grayA, line width=0.5pt},
  xlabel={Coverage (more deferral $\rightarrow$)}, ylabel={Retained accuracy (\%)},
  xmin=0, xmax=1.0, ymin=60, ymax=101, x dir=reverse,
  xtick={1,0.8,0.6,0.4,0.2}, xticklabels={100\%,80\%,60\%,40\%,20\%}, ytick={60,70,80,90,100},
  ymajorgrids, grid style={dashed,gray!25},
  tick style={grayA}, major tick length=1.5pt,
  tick label style={font=\footnotesize}, label style={font=\footnotesize},
  legend style={font=\footnotesize, draw=none, fill=none,
    at={(0.5,1.02)}, anchor=south, legend columns=2, column sep=6pt, cells={anchor=west}, row sep=-1.5pt, inner sep=1pt},
  clip=false,
]
\addplot[fill=blueA!15, draw=none, forget plot] coordinates {BAND_ENS} -- cycle;
\addplot[fill=orangeA!15, draw=none, forget plot] coordinates {BAND_LEARNED} -- cycle;
\addplot[fill=greenA!15, draw=none, forget plot] coordinates {BAND_SYS} -- cycle;
\addplot[fill=grayA!20, draw=none, forget plot] coordinates {BAND_EXACT} -- cycle;
\addplot[blueA, line width=1.2pt, no marks] coordinates {ENS};
\addplot[orangeA, line width=1.2pt, no marks, dashed] coordinates {LEARNED};
\addplot[grayA, line width=1.2pt, no marks, densely dotted] coordinates {EXACT};
\addplot[greenA, line width=1.2pt, no marks, dashdotted] coordinates {SYS};
\legend{{Ensemble, pairs (AURC \aurcEns)}, {Single verifier, pairs (AURC \aurcLearned)}, {Exact match, pairs (AURC \aurcExact)}, {Ensemble, system (AURC \aurcSys)}}
FULLCOV_BRACKET
\end{axis}
\end{tikzpicture}
\caption{Accuracy versus coverage for evaluation pairs and completed QA answers over $20$ seeds. Shaded bands give pointwise $95\%$ $t$-intervals across seeds. Exact matching is flat because all its pairs are equally certain.}
\label{fig:riskcoverage}
\end{figure}
"""
def acc_at_full(fam):
    return next(100 * (1 - p["risk_mean"]) for p in curves[fam] if abs(p["coverage"] - 1.0) < 1e-9)
ens_full, exact_full = acc_at_full("pairs/ensemble"), acc_at_full("pairs/exact_match")
bracket = (r"\draw[grayA, line width=0.6pt, {Bar}-{Bar}] (axis cs:0.985,%.2f) -- (axis cs:0.985,%.2f) "
           r"node[midway, right=1pt, font=\footnotesize, text=black!80] {$+%.1f$ pts};" % (exact_full, ens_full, ens_full - exact_full))
fig = fig.replace("FULLCOV_BRACKET", bracket)
fig = (fig.replace("BAND_ENS", band("pairs/ensemble")).replace("BAND_LEARNED", band("pairs/learned")).replace("BAND_SYS", band("system/ensemble")).replace("BAND_EXACT", band("pairs/exact_match"))
       .replace("ENS", coords("pairs/ensemble")).replace("LEARNED", coords("pairs/learned")).replace("EXACT", coords("pairs/exact_match")).replace("SYS", coords("system/ensemble")))
w("fig_riskcoverage.tex", fig)

# ------------------------------------------------------------------ E3: theory check
import statistics
ratios = []
for seed in agg["seeds"]:
    qa = J(f"multiseed/seed_{seed}.json")["matrix"]["qa_by_verifier"]
    def wrong(gate):
        z=qa[gate]
        n=sum(t["total"] for t in z["by_task"].values())
        ghost=z["by_task"]["abstain"]
        correct_refusals=round(ghost["em"]*ghost["total"])
        assert correct_refusals == ghost["abstained"]
        return n - round(z["em"]*n) - z["abstentions"] + correct_refusals
    ratios.append(wrong("ensemble")/wrong("no_verifier"))
th = J("theory_check.json")["aggregate"]
correction = json.loads(AUDIT.read_text())
b = correction["seed_0_theory_inputs"]
t1, t2 = th["theorem1"], th["theorem2"]
w("tab_theory_rows.tex", "\n".join([
    f"Synthetic ($20$ seeds) & {pm(t1['pi_plus']['mean'], t1['pi_plus']['sd'])} & {pm(t1['alpha_fpr']['mean'], t1['alpha_fpr']['sd'])} & {pm(t1['beta_fnr']['mean'], t1['beta_fnr']['sd'])} & {pm(t1['lambda_star']['mean'], t1['lambda_star']['sd'], 2)} & {th['theorem1_qa_sign_agreement']['lambda_1']*20:.0f}/20 \\\\",
    f"BIRD value linking & {b['match_prevalence']:.3f} & {b['false_positive_rate']:.4f} & {b['false_negative_rate']:.3f} & {b['critical_penalty']:.4f} & --- \\\\",
]) + "\n")
w("macros_e3.tex", "\n".join([
    f"\\newcommand{{\\thDelta}}{{{pmm(t2['delta']['mean'], t2['delta']['sd'])}}}",
    f"\\newcommand{{\\thR}}{{{pmm(t2['r_drifted']['mean'], t2['r_drifted']['sd'])}}}",
    f"\\newcommand{{\\thRzero}}{{{t2['r0_clean']['mean']:.4f}}}",
    f"\\newcommand{{\\thPred}}{{{pmm(t2['predicted_gain']['mean'], t2['predicted_gain']['sd'])}}}",
    f"\\newcommand{{\\thObs}}{{{pmm(t2['observed_join_em_gain']['mean'], t2['observed_join_em_gain']['sd'])}}}",
    f"\\newcommand{{\\thErr}}{{{t2['abs_error']['mean']:.3f}}}",
    f"\\newcommand{{\\thRatioObs}}{{{pmm(statistics.mean(ratios), statistics.stdev(ratios), 2)}}}",
    f"\\newcommand{{\\thAlpha}}{{{t1['alpha_fpr']['mean']:.2f}}}",
    f"\\newcommand{{\\thLamStar}}{{{t1['lambda_star']['mean']:.2f}}}",
]) + "\n")

# ------------------------------------------------------------------ E1: BIRD linkers
e1 = J("e1/analysis.json")
order = [("no pruning, no values", "baseline"), ("none (pruning + values)", "pv_none"), ("exact", "pv_exact"),
         ("fuzzy", "pv_fuzzy"), ("embedding", "pv_embed"), ("verifier, $\\tau{=}0.5$", "pv_verifier"),
         ("verifier, $\\tau{=}0.8$", "pv_verifier_t80"),
         ("oracle gold literals", "pv_oracle"), ("oracle, drifted only", "pv_oracle_driftonly")]
def dd(row, ref, key):
    v = row["vs"].get(ref, {}).get(key)
    if not v:
        return "---"
    return f"{100*v['delta']:+.1f} [{100*v['ci95'][0]:.1f},{100*v['ci95'][1]:.1f}]"
rows = []
for name, tag in order:
    r = e1[tag]
    nh = r["hints"]["questions_with_hints"]
    hinted = "0" if nh == 0 else f"{nh} ({r['hints']['hint_precision']:.2f})"
    bold = tag == "pv_oracle"
    da, ddr = dd(r, "pv_none", "all"), dd(r, "pv_none", "drift")
    if bold:
        da, ddr = f"\\textbf{{{da}}}", f"\\textbf{{{ddr}}}"
    rows.append(f"{name} & {r['ex']:.3f} & {r['ex_drift']:.3f} & {hinted} & {da} & {ddr} \\\\")
w("tab_e1_rows.tex", "\n".join(rows) + "\n")
sel = e1["pv_verifier"]["selective_over_hinted"]["curve"]
w("macros_e1.tex", "\n".join([
    f"\\newcommand{{\\eOneOracleAll}}{{{100*e1['pv_oracle']['vs']['pv_none']['all']['delta']:+.1f}}}",
    f"\\newcommand{{\\eOneOracleDrift}}{{{100*e1['pv_oracle']['vs']['pv_none']['drift']['delta']:+.1f}}}",
    f"\\newcommand{{\\eOneSelFull}}{{{sel[0]['ex_answered']:.3f}}}",
    f"\\newcommand{{\\eOneSelHalf}}{{{sel[-1]['ex_answered']:.3f}}}",
    f"\\newcommand{{\\eOneBaseEx}}{{{e1['baseline']['ex']:.3f}}}",
    f"\\newcommand{{\\eOneBaseDrift}}{{{e1['baseline']['ex_drift']:.3f}}}",
    f"\\newcommand{{\\eOnePvEx}}{{{e1['pv_none']['ex']:.3f}}}",
    f"\\newcommand{{\\eOnePvDrift}}{{{e1['pv_none']['ex_drift']:.3f}}}",
]) + "\n")

# ------------------------------------------------------------------ E7: ICD end-to-end
e7 = J("e7/results.json")
import statistics
def seed_rates(seed, gate):
    tasks = seed["gates"][gate]["by_task"].values()
    n = sum(t["n"] for t in tasks)
    wrong = sum(t["wrong"] for t in tasks)
    refused = sum(t["false_abstain"] for t in tasks)
    return ((n - wrong - refused) / n, wrong / n, refused / n)


def util(g, lam):
    return statistics.mean(em - lam * wr for em, wr, _ in
                           (seed_rates(p, g) for p in e7["per_seed"]))


rows = []
for name, g in (("Exact code match", "exact_match"), ("Prefix / hierarchy rule", "prefix_rule"), ("Embedding cosine ($\\tau{=}0.62$)", "embedding"),
                ("No verifier", "no_verifier"), ("\\textbf{Learned verifier}", "verifier_mlp"), ("Oracle (UB)", "oracle")):
    em, wrong, refused = zip(*(seed_rates(p, g) for p in e7["per_seed"]))
    vals = [name, pm(statistics.mean(em), statistics.stdev(em)),
            f"{statistics.mean(wrong):.3f}", f"{statistics.mean(refused):.3f}"]
    for penalty in (1, 2, 5):
        value = f"{util(g, penalty):.3f}"
        vals.append(r"\textbf{" + value + "}" if g == "verifier_mlp" else value)
    rows.append(" & ".join(vals) + r" \\")
w("tab_e7_rows.tex", "\n".join(rows) + "\n")
m0 = e7["per_seed"][0]["meta"]
counts = [p["meta"]["n_questions"] for p in e7["per_seed"]]
rc = e7["system_risk_coverage_mlp"]
w("macros_e7.tex", "\n".join([
    f"\\newcommand{{\\eSevenNq}}{{{min(counts)}--{max(counts)}}}",
    f"\\newcommand{{\\eSevenNtriples}}{{{m0['n_triples']:,}}}",
    f"\\newcommand{{\\eSevenWrongVer}}{{{100*e7['aggregate']['verifier_mlp']['wrong_rate']['mean']:.1f}}}",
    f"\\newcommand{{\\eSevenWrongNo}}{{{100*e7['aggregate']['no_verifier']['wrong_rate']['mean']:.1f}}}",
    f"\\newcommand{{\\eSevenWrongEmb}}{{{100*e7['aggregate']['embedding']['wrong_rate']['mean']:.1f}}}",
    f"\\newcommand{{\\eSevenFalseVer}}{{{100*e7['aggregate']['verifier_mlp']['false_abstain_rate']['mean']:.1f}}}",
    f"\\newcommand{{\\eSevenEmEmb}}{{{e7['aggregate']['embedding']['em']['mean']:.3f}}}",
    f"\\newcommand{{\\eSevenEmVer}}{{{e7['aggregate']['verifier_mlp']['em']['mean']:.3f}}}",
    f"\\newcommand{{\\eSevenEmNo}}{{{e7['aggregate']['no_verifier']['em']['mean']:.3f}}}",
    f"\\newcommand{{\\eSevenUtilVer}}{{{util('verifier_mlp',5):.3f}}}",
    f"\\newcommand{{\\eSevenUtilNo}}{{{util('no_verifier',5):.3f}}}",
    f"\\newcommand{{\\eSevenAnsAcc}}{{{100*statistics.mean(r['accuracy_at']['1.0'] for r in rc):.1f}}}",
    f"\\newcommand{{\\eSevenAurc}}{{{statistics.mean(r['aurc'] for r in rc):.3f}}}",
]) + "\n")

# ------------------------------------------------------------------ E5: cascades
e5 = J("icd_kg/results_e5_cascade.json")["aggregate_recall@1"]
sig = J("icd_kg/results_e5_cascade.json")["verifier_vs_aggregate"]
rows = []
for name, k in (("Tuned cascade prefix$\\to$fuzzy$\\to$embedding", "cascade_prefix_fuzzy_embed"), ("Logistic fusion (same features)", "logistic"),
                ("Learned verifier (MLP ensemble)", "verifier"), ("Learned verifier + pool-relative features", "verifier_rel")):
    v = sig.get(k)
    rows.append(f"{name} & {pm(e5[k]['mean'], e5[k]['sd'])} & " + ("--- & ---" if v is None else f"${-100*v['mean_delta']:+.1f}$ & {v['n_seeds_verifier_worse']} / {v['n_seeds_verifier_better']}") + " \\\\")
w("tab_e5_rows.tex", "\n".join(rows) + "\n")
w("macros_e5.tex", "\n".join([
    f"\\newcommand{{\\eFiveCascade}}{{{pmm(e5['cascade_prefix_fuzzy_embed']['mean'], e5['cascade_prefix_fuzzy_embed']['sd'])}}}",
    f"\\newcommand{{\\eFiveLogit}}{{{pmm(e5['logistic']['mean'], e5['logistic']['sd'])}}}",
    f"\\newcommand{{\\eFiveVer}}{{{pmm(e5['verifier']['mean'], e5['verifier']['sd'])}}}",
    f"\\newcommand{{\\eFiveVerRel}}{{{pmm(e5['verifier_rel']['mean'], e5['verifier_rel']['sd'])}}}",
    f"\\newcommand{{\\eFiveCascadeDelta}}{{{-100*sig['cascade_prefix_fuzzy_embed']['mean_delta']:.1f}}}",
]) + "\n")

# ------------------------------------------------------------------ E6: label noise
e6 = J("e6/results.json")
rows = []
for rho in ("0.00", "0.05", "0.10", "0.20"):
    bb = correction["label_noise_seed_0"][f"rho_{rho}"]
    ii = e6["icd"]["aggregate"][f"rho_{rho}"]
    rows.append(f"{rho} & {bb['recall_all']:.3f} / {bb['recall_drift']:.3f} & {100*bb['false_positive_rate']:.2f}\\% / {100*bb['false_negative_rate']:.1f}\\% & "
                f"{pm(ii['recall@1']['mean'], ii['recall@1']['sd'])} & {100*ii['fp_rate']['mean']:.2f}\\% / {100*ii['fn_rate']['mean']:.1f}\\% \\\\")
w("tab_e6_rows.tex", "\n".join(rows) + "\n")
print("done")

# ------------------------------------------------------------------ E4: joint regime-aware matcher
e4 = J("e4/results.json")
r4, c4 = e4["aggregate_recall@1"], e4["aggregate_ece"]
w("macros_e4.tex", "\n".join([
    f"\\newcommand{{\\eFourJointBird}}{{{pmm(r4['joint_rel']['bird_all']['mean'], r4['joint_rel']['bird_all']['sd'])}}}",
    f"\\newcommand{{\\eFourJointHqa}}{{{pmm(r4['joint_rel']['hqa']['mean'], r4['joint_rel']['hqa']['sd'])}}}",
    f"\\newcommand{{\\eFourBirdOnlyHqa}}{{{pmm(r4['bird_only_rel']['hqa']['mean'], r4['bird_only_rel']['hqa']['sd'])}}}",
    f"\\newcommand{{\\eFourBirdOnlyBird}}{{{pmm(r4['bird_only_rel']['bird_all']['mean'], r4['bird_only_rel']['bird_all']['sd'])}}}",
    f"\\newcommand{{\\eFourLexHqa}}{{{pmm(r4['lexical']['hqa']['mean'], r4['lexical']['hqa']['sd'])}}}",
    f"\\newcommand{{\\eFourLexBird}}{{{pmm(r4['lexical']['bird_all']['mean'], r4['lexical']['bird_all']['sd'])}}}",
    f"\\newcommand{{\\eFourEceJointHqa}}{{{c4['joint_rel']['hqa']:.3f}}}",
    f"\\newcommand{{\\eFourEceJointBird}}{{{c4['joint_rel']['bird']:.3f}}}",
    f"\\newcommand{{\\eFourEceBirdOnlyHqa}}{{{c4['bird_only_rel']['hqa']:.3f}}}",
]) + "\n")
rows = []
for name, k in (("Lexical (edit ratio / coverage)", "lexical"), ("Dense cosine", "dense"), ("Containment", "containment"),
                ("BIRD-only verifier (24 feats)", "bird_only_rel"), ("HybridQA-only verifier (24 feats)", "hqa_only_rel"),
                ("Joint, base + regime feats", "joint_base"), ("\\textbf{Joint, + pool-relative feats}", "joint_rel")):
    v = r4[k]
    ece = f"{c4[k]['bird']:.3f} / {c4[k]['hqa']:.3f}" if k in c4 else "---"
    rows.append(f"{name} & {pm(v['bird_all']['mean'], v['bird_all']['sd'])} & {pm(v['bird_drift']['mean'], v['bird_drift']['sd'])} & {pm(v['hqa']['mean'], v['hqa']['sd'])} & {ece} \\\\")
w("tab_e4_rows.tex", "\n".join(rows) + "\n")
print("e4 done")

rows = []
for p in e7["per_seed"]:
    m = p["meta"]
    t = m["by_task"]
    assert sum(t.values()) == m["n_questions"]
    rows.append(" & ".join(str(v) for v in (p["seed"],m["n_records"],m["n_test_records"],t["single_table_lookup"],t["table_kg_join"],t["bad_join_backtrack"],t["multi_hop_traverse"],t["abstain"],m["n_questions"]))+r" \\")
w("e7_counts.tex", "\n".join(rows)+"\n")
w("bird_seed_rows.tex", "\n".join(name+" & "+" & ".join(f"{v:.4f}" for v in correction["recall_at_1"][key]["values"])+r" \\" for name,key in [("All","verifier_all"),("Drift","verifier_drift")])+"\n")
