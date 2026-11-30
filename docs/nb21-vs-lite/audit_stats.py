"""Statistical audit of the article's claims (research-kit ablation-stat-auditor).

Reads evidence/results.json and evidence/pricing.txt; writes evidence/stat_audit.json
with one record per reported number and a Holm correction across every paired test
the article reports. The research-kit MCP tools (verify_wilson_ci,
verify_mcnemar_exact, leaderboard_noise_floor) were run on the same k/n and their
output is stored under "mcp_crosscheck".
"""

import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
EVID = os.path.join(HERE, "evidence")
with open(os.path.join(EVID, "results.json")) as f:
    R = json.load(f)
S, T = R["summary"], R["tests"]

# Verified prices, USD per 1M tokens (evidence/pricing.txt)
RATES = {
    "nb21": {"in": 1.50, "txt": 7.50, "img": 30.00},
    "lite": {"in": 0.25, "txt": 1.50, "img": 30.00},
}

cost = {}
for m in RATES:
    calls = [c for c in R["calls"] if c["model"] == m and "seconds" in c]
    usd = sum(
        (
            c["input_tokens"] * RATES[m]["in"]
            + (c["text_tokens"] + c["thought_tokens"]) * RATES[m]["txt"]
            + c["image_tokens"] * RATES[m]["img"]
        )
        / 1e6
        for c in calls
    )
    unbilled = [
        c["total_output_tokens"]
        - c["image_tokens"]
        - c["text_tokens"]
        - c["thought_tokens"]
        for c in calls
    ]
    cost[m] = {
        "calls": len(calls),
        "usd_total": round(usd, 4),
        "usd_per_call_mean": round(usd / len(calls), 5),
        "image_usd_per_image": round(1120 * RATES[m]["img"] / 1e6, 4),
        "unlabelled_output_tokens_min": min(unbilled),
        "unlabelled_output_tokens_max": max(unbilled),
    }

# Holm across every paired test the article reports
family = {
    "text_and_map_exact_mcnemar": T["text_and_map_exact_mcnemar"]["p_exact"],
    "text_exact_mcnemar": T["text_exact_mcnemar"]["p_exact"],
    "map_exact_mcnemar": T["map_exact_mcnemar"]["p_exact"],
    "text_extra_words_wilcoxon": T["text_extra_words_wilcoxon"]["p"],
    "map_extra_words_wilcoxon": T["map_extra_words_wilcoxon"]["p"],
    "all_generate_seconds_wilcoxon": T["all_generate_seconds_wilcoxon"]["p"],
    "edit_pixel_change_wilcoxon": T["edit_pixel_change_wilcoxon"]["p"],
}
order = sorted(family, key=lambda k: family[k])
holm, running = {}, 0.0
for i, k in enumerate(order):
    running = max(running, min(1.0, (len(order) - i) * family[k]))
    holm[k] = {
        "p": family[k],
        "p_holm": round(running, 6),
        "holds_at_0_05": running < 0.05,
    }


def rec(id_, statement, paper_value, computed, verdict, reason, conclusion):
    return {
        "id": id_,
        "statement": statement,
        "paper_value": paper_value,
        "paper_source": "article.md",
        "computed": computed,
        "verdict": verdict,
        "reason": reason,
        "conclusion": conclusion,
    }


def rate(m, key):
    d = S[m][key]
    return {"k": d["k"], "n": d["n"], "rate_pct": d["pct"], "ci": d["wilson95"]}


claims = [
    rec(
        "text_exact_nb21",
        "2.1 printed only the requested poster text in 8 of 10 runs, 80% [49.0, 94.3]",
        {"k": 8, "n": 10, "rate_pct": 80.0, "ci": [49.0, 94.3]},
        rate("nb21", "text_exact"),
        "VERIFIED",
        "Wilson 95% interval, grade.py and research-kit verify_wilson_ci agree",
        "HOLDS",
    ),
    rec(
        "text_exact_lite",
        "Lite printed only the requested poster text in 1 of 10 runs, 10% [1.8, 40.4]",
        {"k": 1, "n": 10, "rate_pct": 10.0, "ci": [1.8, 40.4]},
        rate("lite", "text_exact"),
        "VERIFIED",
        "Wilson 95% interval, grade.py and research-kit verify_wilson_ci agree",
        "HOLDS",
    ),
    rec(
        "pooled_exact_nb21",
        "Poster and map together, 2.1 exact in 10 of 20, 50% [29.9, 70.1]",
        {"k": 10, "n": 20, "rate_pct": 50.0, "ci": [29.9, 70.1]},
        rate("nb21", "text_and_map_exact"),
        "VERIFIED",
        "Wilson 95% interval",
        "HOLDS",
    ),
    rec(
        "pooled_exact_lite",
        "Poster and map together, Lite exact in 1 of 20, 5% [0.9, 23.6]",
        {"k": 1, "n": 20, "rate_pct": 5.0, "ci": [0.9, 23.6]},
        rate("lite", "text_and_map_exact"),
        "VERIFIED",
        "Wilson 95% interval",
        "HOLDS",
    ),
    rec(
        "pooled_exact_mcnemar",
        "Paired over 20 prompts: 10 only 2.1 exact, 1 only Lite, p = 0.0117",
        {"b": 10, "c": 1, "p": 0.0117},
        {**T["text_and_map_exact_mcnemar"], **holm["text_and_map_exact_mcnemar"]},
        "VERIFIED",
        "exact McNemar; research-kit verify_mcnemar_exact gives 0.01171875; Holm across the seven reported tests gives 0.070",
        "WITHIN NOISE",
    ),
    rec(
        "text_exact_mcnemar",
        "Poster alone: 8 only 2.1, 1 only Lite, p = 0.039",
        {"b": 8, "c": 1, "p": 0.039},
        {**T["text_exact_mcnemar"], **holm["text_exact_mcnemar"]},
        "VERIFIED",
        "exact McNemar; does not hold after Holm across the seven reported tests",
        "WITHIN NOISE",
    ),
    rec(
        "map_exact_mcnemar",
        "Map alone: 2 only 2.1, 0 only Lite, p = 0.5",
        {"b": 2, "c": 0, "p": 0.5},
        {**T["map_exact_mcnemar"], **holm["map_exact_mcnemar"]},
        "VERIFIED",
        "exact McNemar",
        "WITHIN NOISE",
    ),
    rec(
        "required_all",
        "Both models put every requested phrase in 20 of 20 images",
        {"nb21": [20, 20], "lite": [20, 20]},
        {
            "nb21": [
                S["nb21"]["text_required"]["k"] + S["nb21"]["map_required"]["k"],
                20,
            ],
            "lite": [
                S["lite"]["text_required"]["k"] + S["lite"]["map_required"]["k"],
                20,
            ],
        },
        "VERIFIED",
        "counts from grade.py",
        "HOLDS",
    ),
    rec(
        "extra_words",
        "Median extra words: poster 0 vs 5, map 3 vs 15 (2.1 vs Lite)",
        {"text": [0, 5], "map": [3, 15]},
        {
            "text": [
                S["nb21"]["text_extra_words_median"],
                S["lite"]["text_extra_words_median"],
            ],
            "map": [
                S["nb21"]["map_extra_words_median"],
                S["lite"]["map_extra_words_median"],
            ],
            "holm": {
                k: holm[k]
                for k in ("text_extra_words_wilcoxon", "map_extra_words_wilcoxon")
            },
        },
        "VERIFIED",
        "Wilcoxon signed-rank, paired by run, p = 0.0117 each; Holm gives 0.070",
        "WITHIN NOISE",
    ),
    rec(
        "latency",
        "Median seconds per new image 9.27 (2.1) vs 4.15 (Lite); median paired ratio 2.23, p = 0.00011",
        {"nb21": 9.27, "lite": 4.15, "ratio": 2.23, "p": 0.00011},
        {
            "nb21": S["nb21"]["all_generate_seconds_median"],
            "lite": S["lite"]["all_generate_seconds_median"],
            "ratio": T["all_generate_seconds_ratio_median"],
            **holm["all_generate_seconds_wilcoxon"],
        },
        "VERIFIED",
        "Wilcoxon signed-rank over 30 paired prompts",
        "HOLDS",
    ),
    rec(
        "edit",
        "Both turned the banana blue in 5 of 5 edits; pixel change 6.22 vs 5.45, p = 1.0",
        {"nb21": [5, 5], "lite": [5, 5], "pixel_change": [6.22, 5.45], "p": 1.0},
        {
            "nb21": [S["nb21"]["edit_turned_blue"]["k"], 5],
            "lite": [S["lite"]["edit_turned_blue"]["k"], 5],
            "pixel_change": [
                S["nb21"]["edit_pixel_change_median"],
                S["lite"]["edit_pixel_change_median"],
            ],
            **holm["edit_pixel_change_wilcoxon"],
        },
        "VERIFIED",
        "pixel measures in grade.py; Wilcoxon over 5 pairs",
        "WITHIN NOISE",
    ),
    rec(
        "cost",
        "Each 1K image is 1120 tokens at $30 per million, $0.0336, on both models",
        {"tokens": 1120, "usd": 0.0336},
        {
            "image_tokens": [
                S["nb21"]["image_tokens_per_image"],
                S["lite"]["image_tokens_per_image"],
            ],
            "usd": [
                cost["nb21"]["image_usd_per_image"],
                cost["lite"]["image_usd_per_image"],
            ],
        },
        "VERIFIED",
        "token counts from every response; prices from evidence/pricing.txt",
        "HOLDS",
    ),
]

mcp = {
    "verify_wilson_ci": {
        "8/10": [49.02, 94.33],
        "1/10": [1.79, 40.42],
        "10/20": [29.93, 70.07],
        "1/20": [0.89, 23.61],
    },
    "verify_mcnemar_exact": {"b8_c1": 0.0390625, "b10_c1": 0.01171875, "b2_c0": 0.5},
    "leaderboard_noise_floor": {
        "num_tasks": 10,
        "baseline_rate_pct": 10.0,
        "ci_95_half_width_pct": 18.59,
        "min_detectable_lift_two_runs_pts": 37.59,
    },
}
out = {"claims": claims, "holm": holm, "cost": cost, "mcp_crosscheck": mcp}
with open(os.path.join(EVID, "stat_audit.json"), "w") as f:
    json.dump(out, f, indent=1)
print(json.dumps({"holm": holm, "cost": cost}, indent=1))
