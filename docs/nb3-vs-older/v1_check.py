"""Send the two Nano Banana 3 feature fields to the v1 API and record the answer.

Both requests carry an option that the docs say is v1beta-only. Output:
evidence/v1-check.txt (the API's own error text).
"""

import os
import time
from typing import Any

from google import genai

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.expanduser("~/gemini.key")) as f:
    client = genai.Client(api_key=f.read().strip(), http_options={"api_version": "v1"})

REQUESTS: dict[str, Any] = {
    "background_transparent": {
        "input": "A banana, isolated on a transparent background.",
        "response_format": {
            "type": "image",
            "image_size": "1K",
            "background": "transparent",
        },
        "generation_config": {"thinking_level": "minimal"},
    },
    "image_config_upscale": {
        "input": [],
        "response_format": {"type": "image", "image_size": "2K"},
        "generation_config": {"image_config": {"task": "upscale"}},
    },
}

lines = [f"v1 API, gemini-nano-banana-3, {time.strftime('%Y-%m-%dT%H:%M:%S%z')}"]
for name, kwargs in REQUESTS.items():
    try:
        client.interactions.create(model="gemini-nano-banana-3", **kwargs)
        lines.append(f"{name}: accepted")
    except Exception as e:  # noqa: BLE001 -- the refusal is the recorded outcome
        lines.append(f"{name}: {type(e).__name__}: {e}")
with open(os.path.join(HERE, "evidence", "v1-check.txt"), "w") as f:
    f.write("\n".join(lines) + "\n")
print("\n".join(lines))
