"""Benchmark Nano Banana 3 against four older Nano Banana models on identical prompts.

Every model: image_size 1K, aspect_ratio 1:1, store=True, v1beta, and its lowest
accepted thinking level (minimal; Nano Banana Pro accepts only low or high, so low).
Calls are sequential; the model order rotates by one position every repeat.
Each call is appended to evidence/runs.jsonl as soon as it returns.

    python3 bench.py            # key from ~/gemini.key
"""

import base64
import json
import os
import time

from google import genai

HERE = os.path.dirname(os.path.abspath(__file__))
EVID = os.path.join(HERE, "evidence")
IMG = os.path.join(EVID, "img")
os.makedirs(IMG, exist_ok=True)
RUNS = os.path.join(EVID, "runs.jsonl")

MODELS = {
    "nb3": "gemini-nano-banana-3",
    "nb21": "gemini-nano-banana-2.1",
    "nb2": "gemini-3.1-flash-image",
    "lite": "gemini-3.1-flash-lite-image",
    "pro": "gemini-3-pro-image",
}
THINKING = {tag: "low" if tag == "pro" else "minimal" for tag in MODELS}

PROMPTS = {
    "text": 'A retro screen-printed poster for a fruit stand. Large bold title text "NANO BANANA" and smaller text "OPEN 9-5" at the bottom. Two-color print, cream and orange.',
    "map": 'A hand-drawn treasure map of a small island with three labelled places: "NORTH BEACH", "LIGHTHOUSE" and "FOREST". Parchment texture, ink lines.',
    "simple": "A single ripe yellow banana on a plain white background, studio product photo, soft shadow.",
    "multi": "Top-down photo of a wooden desk with exactly three red apples, one blue coffee mug, one green notebook, one yellow pencil and one black wristwatch, all clearly separated.",
}
REPS = {"text": 10, "map": 10, "simple": 5, "multi": 5}
EDIT_PROMPT = (
    "Make the banana bright blue. Keep the background, lighting and framing unchanged."
)

with open(os.path.expanduser("~/gemini.key")) as f:
    client = genai.Client(
        api_key=f.read().strip(),
        http_options={"api_version": "v1beta", "timeout": 300_000},
    )


def modality_tokens(items, modality):
    return sum(
        i.tokens or 0
        for i in (items or [])
        if str(i.modality).lower().endswith(modality)
    )


def call(tag, test, rep, prompt, prev=None):
    kwargs = {"previous_interaction_id": prev} if prev else {}
    row = {"model": tag, "model_id": MODELS[tag], "test": test, "rep": rep}
    t0 = time.perf_counter()
    try:
        it = client.interactions.create(
            model=MODELS[tag],
            input=prompt,
            response_format={
                "type": "image",
                "image_size": "1K",
                "aspect_ratio": "1:1",
            },
            generation_config={"thinking_level": THINKING[tag]},
            store=True,
            **kwargs,
        )
    except Exception as e:  # noqa: BLE001 -- any failure is a recorded outcome of the call
        row["error"] = f"{type(e).__name__}: {e}"[:500]
        return row
    row["seconds"] = round(time.perf_counter() - t0, 3)
    row["id"] = it.id
    img = it.output_image
    if img and img.data:
        data = base64.b64decode(img.data) if isinstance(img.data, str) else img.data
        ext = "png" if "png" in (img.mime_type or "") else "jpg"
        name = f"{test}_{tag}_r{rep:02d}.{ext}"
        with open(os.path.join(IMG, name), "wb") as f:
            f.write(data)
        row["file"] = f"img/{name}"
    u = it.usage
    if u:
        row.update(
            input_tokens=u.total_input_tokens or 0,
            thought_tokens=u.total_thought_tokens or 0,
            image_tokens=modality_tokens(u.output_tokens_by_modality, "image"),
            text_tokens=modality_tokens(u.output_tokens_by_modality, "text"),
            total_output_tokens=u.total_output_tokens or 0,
        )
    return row


def log(row):
    with open(RUNS, "a") as f:
        f.write(json.dumps(row) + "\n")
    print(
        json.dumps(
            {k: row.get(k) for k in ("model", "test", "rep", "seconds", "error")}
        ),
        flush=True,
    )


def order(rep):
    tags = list(MODELS)
    k = (rep - 1) % len(tags)
    return tags[k:] + tags[:k]


if __name__ == "__main__":
    started = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    simple_ids = {}
    for rep in range(1, max(REPS.values()) + 1):
        for test, prompt in PROMPTS.items():
            if rep > REPS[test]:
                continue
            for tag in order(rep):
                row = call(tag, test, rep, prompt)
                log(row)
                if test == "simple" and "id" in row:
                    simple_ids[(tag, rep)] = row["id"]
    # Stateful edit of each repeat's own "simple" image
    for rep in range(1, REPS["simple"] + 1):
        for tag in order(rep):
            prev = simple_ids.get((tag, rep))
            if prev:
                log(call(tag, "edit", rep, EDIT_PROMPT, prev=prev))
    with open(os.path.join(EVID, "bench-meta.json"), "w") as f:
        json.dump(
            {
                "started": started,
                "finished": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                "models": MODELS,
                "reps": REPS,
                "prompts": PROMPTS,
                "edit_prompt": EDIT_PROMPT,
                "settings": {
                    "image_size": "1K",
                    "aspect_ratio": "1:1",
                    "thinking_level": THINKING,
                },
                "google_genai": __import__("google.genai").genai.__version__,
            },
            f,
            indent=1,
        )
