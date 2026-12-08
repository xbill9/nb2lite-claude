"""Cost per model and a Holm correction across the article's paired tests.

Reads evidence/results.json; prices are the standard-tier rates quoted in
evidence/pricing.txt. Writes evidence/stat_audit.json.
"""

import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
EVID = os.path.join(HERE, "evidence")
with open(os.path.join(EVID, "results.json")) as f:
    R = json.load(f)
S, T = R["summary"], R["tests"]

# Verified prices, USD per 1M tokens, standard tier (evidence/pricing.txt)
RATES = {
    "nb3": {"in": 1.50, "txt": 7.50, "img": 30.00},
    "nb21": {"in": 1.50, "txt": 7.50, "img": 30.00},
    "nb2": {"in": 0.50, "txt": 3.00, "img": 60.00},
    "lite": {"in": 0.25, "txt": 1.50, "img": 30.00},
    "pro": {"in": 2.00, "txt": 12.00, "img": 120.00},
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
    imgs = sorted({c["image_tokens"] for c in calls if "file" in c})
    cost[m] = {
        "calls": len(calls),
        "usd_total": round(usd, 4),
        "usd_per_call_mean": round(usd / len(calls), 5),
        "image_tokens_per_image": imgs,
        "image_usd_per_image": [round(t * RATES[m]["img"] / 1e6, 4) for t in imgs],
        "thought_tokens_mean": round(
            sum(c["thought_tokens"] for c in calls) / len(calls), 1
        ),
    }

# Holm across every paired test the article reports: for each older model,
# pooled exact text, all-prompt latency, and edit pixel change.
REPORTED = (
    "text_and_map_exact_mcnemar",
    "all_generate_seconds_wilcoxon",
    "edit_pixel_change_wilcoxon",
)
family = {}
for pair, tests in T.items():
    for name in REPORTED:
        t = tests[name]
        family[f"{pair}.{name}"] = t.get("p_exact", t.get("p"))
order = sorted(family, key=lambda k: family[k])
holm, running = {}, 0.0
for i, k in enumerate(order):
    running = max(running, min(1.0, (len(order) - i) * family[k]))
    holm[k] = {
        "p": family[k],
        "p_holm": round(running, 6),
        "holds_at_0_05": running < 0.05,
    }

out = {"holm": holm, "cost": cost}
with open(os.path.join(EVID, "stat_audit.json"), "w") as f:
    json.dump(out, f, indent=1)
print(json.dumps(out, indent=1))
