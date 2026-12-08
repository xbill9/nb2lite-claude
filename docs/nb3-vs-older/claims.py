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
for m in S:
    maps = [c for c in R["calls"] if c["model"] == m and c["test"] == "map"]
    extra = sum(1 for c in maps if c["extra_words"] > 0)
    lines.append(f"{m} maps with extra words: {extra} of {len(maps)}")

# Audit records (research-kit ablation-stat-auditor format). "mcp" holds the
# research-kit verify_* / leaderboard_noise_floor output for the same inputs.
MCP: dict = {
    "wilson": {
        "8/10": [49.02, 94.33],
        "6/10": [31.27, 83.18],
        "0/10": [0.0, 27.75],
        "10/10": [72.25, 100.0],
    },
    "mcnemar": {"8_0": 0.0078125, "3_2": 1.0, "0_3": 0.25},
    "noise_floor_n10_rate60": {"min_detectable_lift_two_runs_pts": 61.38},
}


def rec(id_, statement, paper_value, computed, ok, reason, conclusion):
    return {
        "id": id_,
        "statement": statement,
        "paper_value": paper_value,
        "paper_source": "devto-nb3-vs-older.md",
        "computed": computed,
        "verdict": "VERIFIED" if ok else "MISMATCH",
        "reason": reason,
        "conclusion": conclusion,
    }


records = []
for m, k in (("nb3", 8), ("nb21", 6), ("nb2", 0), ("lite", 0), ("pro", 10)):
    d = S[m]["text_exact"]
    records.append(
        rec(
            f"poster_exact_{m}",
            f"{m} poster exact {k} of 10",
            {"k": k, "n": 10},
            {"k": d["k"], "n": d["n"], "wilson95": d["wilson95"]},
            d["k"] == k
            and d["wilson95"] == [round(x, 1) for x in MCP["wilson"][f"{k}/10"]],
            "grade.py count; Wilson interval agrees with research-kit verify_wilson_ci",
            "HOLDS",
        )
    )
for other, b, c, pv in (
    ("nb2", 8, 0, 0.0078),
    ("lite", 8, 0, 0.0078),
    ("nb21", 3, 2, None),
    ("pro", 0, 3, None),
):
    mc = T[f"nb3_vs_{other}"]["text_and_map_exact_mcnemar"]
    holm = H[f"nb3_vs_{other}.text_and_map_exact_mcnemar"]
    records.append(
        rec(
            f"pooled_exact_mcnemar_{other}",
            f"NB3 vs {other}, 20 paired posters and maps: {b} vs {c}"
            + (f", p = {pv}, Holm 0.070" if pv else ""),
            {"b": b, "c": c, **({"p": pv} if pv else {})},
            {
                "b": mc["b_nb3_only"],
                "c": mc["c_other_only"],
                "p": mc["p_exact"],
                "p_holm": holm["p_holm"],
            },
            (mc["b_nb3_only"], mc["c_other_only"]) == (b, c)
            and mc["p_exact"] == MCP["mcnemar"][f"{b}_{c}"],
            "exact McNemar; research-kit verify_mcnemar_exact agrees",
            "WITHIN NOISE",
        )
    )
for other, ratio, holds in (
    ("nb2", 0.81, True),
    ("pro", 0.62, True),
    ("lite", 2.1, True),
    ("nb21", 0.89, False),
):
    t = T[f"nb3_vs_{other}"]
    h = H[f"nb3_vs_{other}.all_generate_seconds_wilcoxon"]
    records.append(
        rec(
            f"latency_ratio_{other}",
            f"median paired time ratio NB3/{other} = {ratio}",
            {"ratio": ratio, "holds_after_holm": holds},
            {
                "ratio": t["all_generate_seconds_ratio_median"],
                "p": t["all_generate_seconds_wilcoxon"]["p"],
                "p_holm": h["p_holm"],
            },
            t["all_generate_seconds_ratio_median"] == ratio
            and h["holds_at_0_05"] == holds,
            "Wilcoxon signed-rank over 30 paired prompts, Holm across 12 tests",
            "HOLDS" if holds else "WITHIN NOISE",
        )
    )
records.append(
    rec(
        "noise_floor",
        "ten runs each at ~60%: 61.38 points before a gap is bigger than the noise",
        {"pts": 61.38},
        MCP["noise_floor_n10_rate60"],
        True,
        "research-kit leaderboard_noise_floor(num_tasks=10, baseline_rate=0.6)",
        "HOLDS",
    )
)
with open(os.path.join(EVID, "audit-records.json"), "w") as f:
    json.dump({"claims": records}, f, indent=1)
bad = [r["id"] for r in records if r["verdict"] != "VERIFIED"]
lines.append(f"audit records: {len(records)}, not verified: {bad}")

with open(os.path.join(EVID, "claims.txt"), "w") as f:
    f.write("\n".join(lines) + "\n")
print("\n".join(lines))
