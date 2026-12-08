"""Grade the five-model benchmark and compute every statistic the article quotes.

Paired tests compare Nano Banana 3 with each older model, run by run.

Inputs: evidence/runs.jsonl, evidence/transcripts.json, evidence/img/.
Output: evidence/results.json (per-call grades + summary + tests).

Text tests (code-graded from transcripts):
  required  - every requested phrase appears at least once (text joined across lines)
  exact     - every requested phrase appears exactly once and no other words appear
              (single-letter compass points N/E/S/W are ignored on the map)
  extra_words - count of words beyond the requested ones
Edit test (code-graded from pixels):
  blue_share - share of coloured pixels with a blue hue (180-260 deg)
  turned_blue - blue_share >= 0.5
  pixel_change - mean absolute grey-level difference from the image before the edit (0-255)
"""

import collections
import colorsys
import json
import math
import os
import re
import statistics

from PIL import Image
from scipy import stats  # type: ignore[import-untyped]

HERE = os.path.dirname(os.path.abspath(__file__))
EVID = os.path.join(HERE, "evidence")
REQUIRED = {
    "text": ["NANO BANANA", "OPEN 9-5"],
    "map": ["NORTH BEACH", "LIGHTHOUSE", "FOREST"],
}
IGNORE = {"map": {"N", "E", "S", "W"}}
MODELS = ("nb3", "nb21", "nb2", "lite", "pro")
OLDER = MODELS[1:]  # every paired test is Nano Banana 3 against one of these


def words(s):
    return re.findall(r"[A-Z0-9]+(?:-[A-Z0-9]+)*", s.upper())


def grade_text(test, elements):
    # A phrase may wrap across lines, so text elements are joined with spaces;
    # spacing around hyphens ("9 - 5") is normalised.
    joined = re.sub(r"\s*-\s*", "-", " ".join(e.upper() for e in elements))
    counts = {p: len(re.findall(re.escape(p), joined)) for p in REQUIRED[test]}
    have = collections.Counter(
        w for e in elements for w in words(e) if w not in IGNORE.get(test, set())
    )
    want = collections.Counter(w for p in REQUIRED[test] for w in words(p))
    extra = sum((have - want).values())
    return {
        "phrase_counts": counts,
        "required": all(c >= 1 for c in counts.values()),
        "exact": all(c == 1 for c in counts.values()) and extra == 0,
        "extra_words": extra,
    }


def blue_share(path):
    im = Image.open(os.path.join(EVID, path)).convert("RGB").resize((256, 256))
    coloured = blue = 0
    for r, g, b in im.getdata():
        h, s, v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
        if s > 0.25 and v > 0.2:
            coloured += 1
            blue += 180 <= h * 360 <= 260
    return blue / coloured if coloured else 0.0


def grey(path):
    return list(
        Image.open(os.path.join(EVID, path)).convert("L").resize((256, 256)).getdata()
    )


def wilson(k, n, z=1.959963984540054):
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(100 * (c - h), 1), round(100 * (c + h), 1)]


def mcnemar(pairs):
    b = sum(1 for x, y in pairs if x and not y)  # nb3 only
    c = sum(1 for x, y in pairs if y and not x)  # older model only
    p = stats.binomtest(b, b + c, 0.5).pvalue if b + c else 1.0
    return {"b_nb3_only": b, "c_other_only": c, "n_pairs": len(pairs), "p_exact": p}


def wilcoxon(a, b):
    if all(x == y for x, y in zip(a, b)):
        return {"n_pairs": len(a), "statistic": None, "p": 1.0, "all_ties": True}
    r = stats.wilcoxon(a, b)
    return {"n_pairs": len(a), "statistic": float(r.statistic), "p": float(r.pvalue)}


with open(os.path.join(EVID, "runs.jsonl")) as f:
    rows = [json.loads(line) for line in f]
with open(os.path.join(EVID, "transcripts.json")) as f:
    transcripts = json.load(f)
by = {(r["model"], r["test"], r["rep"]): r for r in rows}

for r in rows:
    if "file" not in r:
        continue
    if r["test"] in REQUIRED:
        r.update(grade_text(r["test"], transcripts[r["file"]]))
    if r["test"] in ("simple", "edit"):
        r["blue_share"] = round(blue_share(r["file"]), 4)
    if r["test"] == "edit":
        r["turned_blue"] = r["blue_share"] >= 0.5
        before = by.get((r["model"], "simple", r["rep"]), {}).get("file")
        if before:
            a, b = grey(before), grey(r["file"])
            r["pixel_change"] = round(sum(abs(x - y) for x, y in zip(a, b)) / len(a), 2)

summary: dict = {}
tests: dict = {}
for m in MODELS:
    mine = [r for r in rows if r["model"] == m]
    ok = [r for r in mine if "seconds" in r]
    s = {
        "calls": len(mine),
        "errors": sum("error" in r for r in mine),
        "images": sum("file" in r for r in mine),
        "thought_tokens_total": sum(r.get("thought_tokens", 0) for r in ok),
        "image_tokens_per_image": sorted(
            {r.get("image_tokens") for r in ok if "file" in r}
        ),
    }
    for t in ("text", "map", "simple", "multi", "edit"):
        secs = [r["seconds"] for r in ok if r["test"] == t]
        if secs:
            s[f"{t}_seconds_median"] = round(statistics.median(secs), 2)
            s[f"{t}_seconds_min"] = round(min(secs), 2)
            s[f"{t}_seconds_max"] = round(max(secs), 2)
    gen = [r["seconds"] for r in ok if r["test"] != "edit"]
    s["all_generate_seconds_min"] = round(min(gen), 2)
    s["all_generate_seconds_max"] = round(max(gen), 2)
    s["all_generate_seconds_median"] = round(statistics.median(gen), 2)
    for t in REQUIRED:
        g = [r for r in ok if r["test"] == t and "exact" in r]
        for crit in ("required", "exact"):
            k = sum(r[crit] for r in g)
            s[f"{t}_{crit}"] = {
                "k": k,
                "n": len(g),
                "pct": round(100 * k / len(g), 1),
                "wilson95": wilson(k, len(g)),
            }
        s[f"{t}_extra_words_median"] = statistics.median(r["extra_words"] for r in g)
    both = [r for r in ok if r["test"] in REQUIRED and "exact" in r]
    k = sum(r["exact"] for r in both)
    s["text_and_map_exact"] = {
        "k": k,
        "n": len(both),
        "pct": round(100 * k / len(both), 1),
        "wilson95": wilson(k, len(both)),
    }
    e = [r for r in ok if r["test"] == "edit"]
    k = sum(r["turned_blue"] for r in e)
    s["edit_turned_blue"] = {
        "k": k,
        "n": len(e),
        "pct": round(100 * k / len(e), 1),
        "wilson95": wilson(k, len(e)),
    }
    s["edit_pixel_change_median"] = statistics.median(r["pixel_change"] for r in e)
    s["simple_blue_share_max"] = max(
        r["blue_share"] for r in ok if r["test"] == "simple"
    )
    s["edit_blue_share_min"] = min(r["blue_share"] for r in e)
    summary[m] = s


def paired(test, key, other):
    out = []
    for (m, t, rep), r in by.items():
        if m == "nb3" and t == test:
            o = by.get((other, t, rep))
            if o and key in r and key in o:
                out.append((r[key], o[key]))
    return out


for other in OLDER:
    T = tests[f"nb3_vs_{other}"] = {}
    for t in REQUIRED:
        T[f"{t}_exact_mcnemar"] = mcnemar(paired(t, "exact", other))
        T[f"{t}_required_mcnemar"] = mcnemar(paired(t, "required", other))
        xw = paired(t, "extra_words", other)
        T[f"{t}_extra_words_wilcoxon"] = wilcoxon(
            [a for a, _ in xw], [b for _, b in xw]
        )
    T["text_and_map_exact_mcnemar"] = mcnemar(
        paired("text", "exact", other) + paired("map", "exact", other)
    )
    for t in ("text", "map", "simple", "multi", "edit"):
        p = paired(t, "seconds", other)
        T[f"{t}_seconds_wilcoxon"] = wilcoxon([a for a, _ in p], [b for _, b in p])
    allp = [
        x
        for t in ("text", "map", "simple", "multi")
        for x in paired(t, "seconds", other)
    ]
    T["all_generate_seconds_wilcoxon"] = wilcoxon(
        [a for a, _ in allp], [b for _, b in allp]
    )
    T["all_generate_seconds_ratio_median"] = round(
        statistics.median(a / b for a, b in allp), 2
    )
    pc = paired("edit", "pixel_change", other)
    T["edit_pixel_change_wilcoxon"] = wilcoxon([a for a, _ in pc], [b for _, b in pc])
    T["edit_turned_blue_mcnemar"] = mcnemar(paired("edit", "turned_blue", other))

with open(os.path.join(EVID, "results.json"), "w") as f:
    json.dump({"summary": summary, "tests": tests, "calls": rows}, f, indent=1)
print(json.dumps({"summary": summary, "tests": tests}, indent=1))
