"""Print the counts and rounded p-values the article quotes, computed from the results.

Reads evidence/results.json and evidence/stat_audit.json; writes evidence/claims.txt.
"""

import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
EVID = os.path.join(HERE, "evidence")
with open(os.path.join(EVID, "results.json")) as f:
    R = json.load(f)
with open(os.path.join(EVID, "stat_audit.json")) as f:
    H = json.load(f)["holm"]
S, T = R["summary"], R["tests"]
lines = []
for m, s in S.items():
    present = s["text_required"]["k"] + s["map_required"]["k"]
    n = s["text_required"]["n"] + s["map_required"]["n"]
    lines.append(f"{m} requested phrases present: {present} of {n}")
    e = s["edit_turned_blue"]
    lines.append(f"{m} edit turned blue: {e['k']} of {e['n']}")
for pair, t in T.items():
    mc = t["text_and_map_exact_mcnemar"]
    lines.append(
        f"{pair} pooled exact: {mc['b_nb3_only']} vs {mc['c_other_only']}, "
        f"p = {mc['p_exact']:.4f}, "
        f"Holm p = {H[pair + '.text_and_map_exact_mcnemar']['p_holm']:.3f}"
    )
    w = t["all_generate_seconds_wilcoxon"]
    lines.append(
        f"{pair} latency: ratio {t['all_generate_seconds_ratio_median']}, "
        f"p = {w['p']:.4f}, "
        f"Holm p = {H[pair + '.all_generate_seconds_wilcoxon']['p_holm']:.3f}"
    )
with open(os.path.join(EVID, "claims.txt"), "w") as f:
    f.write("\n".join(lines) + "\n")
print("\n".join(lines))
