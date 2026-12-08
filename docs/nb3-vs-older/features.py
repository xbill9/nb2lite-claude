"""Send each Nano Banana 3 feature request to every model and record the answer.

One call per (model, feature), v1beta, 1:1. A refusal is the API's own HTTP 400
message; an accepted call records the returned MIME type, pixel size, colour
mode, alpha range and SVG presence. Output: evidence/features.json.

    python3 features.py          # key from ~/gemini.key; run after bench.py
"""

import base64
import io
import json
import os
import time

from bench import MODELS, THINKING
from google import genai
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
EVID = os.path.join(HERE, "evidence")
OUT = os.path.join(EVID, "features.json")
FEAT = os.path.join(EVID, "img", "features")
os.makedirs(FEAT, exist_ok=True)

with open(os.path.expanduser("~/gemini.key")) as f:
    client = genai.Client(
        api_key=f.read().strip(),
        http_options={"api_version": "v1beta", "timeout": 600_000},
    )

# A 1K input for the upscale request: the bench's own first "simple" image
with open(os.path.join(EVID, "img", "simple_nb3_r01.jpg"), "rb") as fb:
    UPSCALE_INPUT = {
        "type": "image",
        "mime_type": "image/jpeg",
        "data": base64.b64encode(fb.read()).decode(),
    }


def features(tag):
    level = {"thinking_level": THINKING[tag]}
    return {
        "transparent_1k": {
            "input": "A single ripe yellow banana, isolated on a transparent background.",
            "response_format": {
                "type": "image",
                "image_size": "1K",
                "aspect_ratio": "1:1",
                "background": "transparent",
            },
            "generation_config": level,
        },
        "upscale_2k": {
            "input": [UPSCALE_INPUT],
            "response_format": {"type": "image", "image_size": "2K"},
            "generation_config": {"image_config": {"task": "upscale"}},
        },
        "svg_layering_1k": {
            "input": 'A flat two-colour badge with the words "NANO BANANA" around a banana icon.',
            "response_modalities": ["text", "image"],
            "response_format": {
                "type": "image",
                "image_size": "1K",
                "aspect_ratio": "1:1",
            },
            "generation_config": {**level, "image_config": {"task": "svg_layering"}},
        },
        "generate_8k": {
            "input": "A single ripe yellow banana on a plain white background, studio product photo.",
            "response_format": {
                "type": "image",
                "image_size": "8K",
                "aspect_ratio": "1:1",
            },
            "generation_config": level,
        },
    }


def outputs(it):
    """Every image item in the model's output steps (SVG and PNG preview included)."""
    found = []
    for step in it.steps or []:
        if getattr(step, "type", None) != "model_output":
            continue
        for item in step.content or []:
            if getattr(item, "type", None) == "image" and item.data:
                data = (
                    base64.b64decode(item.data)
                    if isinstance(item.data, str)
                    else item.data
                )
                found.append((item.mime_type or "", data))
    return found


def run(tag, name, kwargs):
    row = {"model": tag, "model_id": MODELS[tag], "feature": name}
    t0 = time.perf_counter()
    try:
        it = client.interactions.create(model=MODELS[tag], store=True, **kwargs)
    except Exception as e:  # noqa: BLE001 -- a refusal is the recorded outcome
        row.update(accepted=False, error=f"{type(e).__name__}: {e}"[:600])
        return row
    row.update(accepted=True, seconds=round(time.perf_counter() - t0, 2))
    row["outputs"] = []
    for i, (mime, data) in enumerate(outputs(it)):
        o = {"mime_type": mime, "bytes": len(data)}
        ext = "svg" if "svg" in mime else "png" if "png" in mime else "jpg"
        name_ = f"{name}_{tag}_{i}.{ext}"
        if ext != "svg":
            im = Image.open(io.BytesIO(data))
            o.update(size=list(im.size), mode=im.mode)
            if im.mode == "RGBA":
                o["alpha_extrema"] = list(im.getchannel("A").getextrema())
            if max(im.size) > 2048:  # keep evidence small; dimensions are recorded
                im = im.convert("RGB")
                im.thumbnail((1024, 1024))
                name_ = name_.rsplit(".", 1)[0] + "_thumb.jpg"
                buf = io.BytesIO()
                im.save(buf, "JPEG", quality=85)
                data = buf.getvalue()
        else:
            text = data.decode("utf-8", "replace")
            o.update(text_elements=text.count("<text"), groups=text.count("<g"))
        with open(os.path.join(FEAT, name_), "wb") as f:
            f.write(data)
        o["file"] = f"img/features/{name_}"
        row["outputs"].append(o)
    u = it.usage
    if u:
        row.update(
            input_tokens=u.total_input_tokens or 0,
            thought_tokens=u.total_thought_tokens or 0,
            total_output_tokens=u.total_output_tokens or 0,
        )
    return row


if __name__ == "__main__":
    rows = []
    for tag in MODELS:
        for name, kwargs in features(tag).items():
            row = run(tag, name, kwargs)
            rows.append(row)
            print(
                json.dumps(
                    {
                        k: row.get(k)
                        for k in ("model", "feature", "accepted", "seconds", "error")
                    }
                ),
                flush=True,
            )
    with open(OUT, "w") as f:
        json.dump(
            {"run": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "rows": rows}, f, indent=1
        )
