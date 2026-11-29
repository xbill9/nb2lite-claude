"""Transcribe the visible text in benchmark images with a Gemini text model.

The model only reads text; every match, count and pass/fail is computed in
grade.py. Output: evidence/transcripts.json, {file: [text elements]}.

    python3 transcribe.py [image ...]   # default: every text_/map_ image in evidence/img
"""

import glob
import json
import os
import sys

from google import genai

HERE = os.path.dirname(os.path.abspath(__file__))
EVID = os.path.join(HERE, "evidence")
OUT = os.path.join(EVID, "transcripts.json")
READER = "gemini-3.5-flash"
INSTRUCTION = (
    "Transcribe every piece of text visible in this image, including small labels, "
    "signs, captions and single letters. Return a JSON array of strings, one string "
    "per separate text element, exactly as written (keep case and spelling, even if "
    "misspelled or garbled). Return [] if there is no text. Output only the JSON."
)

client = genai.Client(api_key=open(os.path.expanduser("~/gemini.key")).read().strip())


def transcribe(path: str) -> list[str]:
    import base64

    mime = "image/png" if path.endswith(".png") else "image/jpeg"
    data = base64.b64encode(open(path, "rb").read()).decode()
    it = client.interactions.create(
        model=READER,
        input=[
            {"type": "image", "data": data, "mime_type": mime},
            {"type": "text", "text": INSTRUCTION},
        ],
        generation_config={"temperature": 0},
    )
    text = (it.output_text or "").strip()
    if text.startswith("```"):
        text = text.strip("`").split("\n", 1)[1].rsplit("```", 1)[0]
    return json.loads(text)


if __name__ == "__main__":
    paths = sys.argv[1:] or sorted(
        glob.glob(os.path.join(EVID, "img", "text_*"))
        + glob.glob(os.path.join(EVID, "img", "map_*"))
    )
    out = json.load(open(OUT)) if os.path.exists(OUT) and not sys.argv[1:] else {}
    for p in paths:
        key = os.path.relpath(p, EVID) if p.startswith(EVID) else p
        if key in out:
            continue
        out[key] = transcribe(p)
        print(key, json.dumps(out[key]), flush=True)
    if not sys.argv[1:]:
        out["_reader"] = READER
        json.dump(out, open(OUT, "w"), indent=1)
