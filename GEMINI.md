# 🌌 Gemini Interactions API Reference

The **Interactions API** is the next-generation stateful endpoint for Gemini's multi-turn, high-efficiency models. Unlike stateless generations, interactions allow you to store and iteratively refine context—enabling stateful image editing with `gemini-nano-banana-3` (Nano Banana 3).

---

## 🏗️ Stateful vs. Stateless Architecture

Traditional image generation models are completely stateless: every change requires submitting a brand new text prompt and starting from scratch, resulting in a loss of pixel consistency, character continuity, and structural alignment.

With the **Interactions API**:
1. **The Core Generation**: Generates an initial high-fidelity image and returns a unique `interaction_id` representing that session's state on Google's servers.
2. **Context Persistence**: When editing, you pass the `previous_interaction_id`. The model retrieves the precise context and latent state from your previous turn.
3. **Refinement**: It applies your natural language edit directly onto the existing canvas, maintaining exceptional continuity (e.g., matching the same character, clothing, background structure, lighting, and art style).

```mermaid
sequenceDiagram
    autonumber
    actor Dev as Developer / Agent
    participant API as Gemini Interactions API
    participant Store as Session Context Store

    Dev->>API: Generate Image (prompt, store=True)
    API->>Store: Persist visual context
    API-->>Dev: Return Image + interaction_id (e.g., int_123)

    Dev->>API: Edit Image (previous_interaction_id=int_123, edit_prompt, store=True)
    API->>Store: Retrieve context for int_123
    API->>Store: Persist updated visual context
    API-->>Dev: Return Edited Image + new interaction_id (e.g., int_456)
```

---

## 🎨 Nano Banana 3 (`gemini-nano-banana-3`) Cheat Sheet

Nano Banana 3 (`gemini-nano-banana-3`, December 2026) generates and edits images at `1K`, `2K`, `4K` and `8K` (default `1K`). Standard pricing is the same as Nano Banana 2.1 up to 4K: $0.0336 per 1K image, $0.0504 per 2K, $0.113 per 4K, and $0.3402 per 8K; thinking tokens are billed at the text-output rate. It adds native alpha transparency, layer decomposition, object segmentation, direct upsampling, layered SVG output and hard-mask editing; this server wraps transparency and upsampling. Those features are v1beta-only: the v1 API returns HTTP 400 for `response_format.background` and `generation_config.image_config`. This server always requests `1K` and defaults to `minimal` thinking, the cheapest combination.

### 🔑 Essential Parameters

| Parameter | Type | Description |
| :--- | :--- | :--- |
| **`model`** | `str` | Must be set to `"gemini-nano-banana-3"`. |
| **`input`** | `str` \| `list` | Text description or a list containing base64 images and text prompts. |
| **`response_format`** | `dict` | e.g. `{"type": "image"}`. Supports `"aspect_ratio"` (e.g. `"1:1"`, `"16:9"`, `"9:16"`) and `"image_size"` (`"1K"`, `"2K"`, `"4K"`, `"8K"`; uppercase K required). On v1beta, `"background"`: `"auto"` (default), `"opaque"` or `"transparent"` (RGBA PNG). |
| **`generation_config`**| `dict` | Configuration for `thinking_level`: `'minimal'`, `'medium'` (API default), or `'high'`. On v1beta, `{"image_config": {"task": "upscale"}}` enlarges the input images (no text, no aspect ratio) and `"svg_layering"` returns an editable SVG. |
| **`previous_interaction_id`** | `str` | Performs stateful image editing/refinement on a prior turn's image. |
| **`store`** | `bool` | Set to `True` to allow subsequent stateful edits on the image. |

### 🐍 Python SDK Example

```python
import base64
from google import genai

client = genai.Client(http_options={"api_version": "v1beta"})

# 1. Generate an initial image
interaction = client.interactions.create(
    model="gemini-nano-banana-3",
    input="An astronaut cooking instant ramen in zero gravity, retro anime style",
    response_format={"type": "image", "aspect_ratio": "16:9", "image_size": "1K"},
    generation_config={"thinking_level": "minimal"},
    store=True,
)

# 2. Stateful Edit: Modify the existing image
edited_interaction = client.interactions.create(
    model="gemini-nano-banana-3",
    previous_interaction_id=interaction.id,
    input="Make the spacesuit neon green and add floating ramen chopsticks",
    response_format={"type": "image"},
    store=True,
)

# 3. Local Image Edit (In-line Base64 Upload)
with open("my_sketch.png", "rb") as f:
    b64_data = base64.b64encode(f.read()).decode("utf-8")

local_edit = client.interactions.create(
    model="gemini-nano-banana-3",
    input=[
        {"type": "image", "data": b64_data, "mime_type": "image/png"},
        {
            "type": "text",
            "text": "Turn this rough drawing into a high-fidelity 3D model render",
        },
    ],
    response_format={"type": "image", "aspect_ratio": "4:3"},
    store=True,
)

# 4. Transparent cut-out (RGBA PNG), then upscale the first image to 2K
sticker = client.interactions.create(
    model="gemini-nano-banana-3",
    input="A cartoon banana mascot, isolated on a transparent background",
    response_format={"type": "image", "image_size": "1K", "background": "transparent"},
    generation_config={"thinking_level": "minimal"},
    store=True,
)
upscaled = client.interactions.create(
    model="gemini-nano-banana-3",
    previous_interaction_id=interaction.id,
    input=[],
    response_format={"type": "image", "image_size": "2K"},
    generation_config={"image_config": {"task": "upscale"}},
    store=True,
)
```

---

## 🛠️ Mapping API Concepts to the MCP Server

The tools in this repository wrap the raw Python SDK calls with robustness features designed for direct tool-use by LLM agents:

### 1. Model Selection
Our server abstracts model naming using the `GEMINI_MODEL_NAME` environment variable (defaulting to `"gemini-nano-banana-3"`). This allows easy hot-swapping or testing newer model revisions without code changes.

### 2. File Persistence & Security
All response images are received as base64-encoded or raw byte data. The server automatically detects the returned mime-type (PNG, JPEG, WebP) and handles the physical file write to a directory specified by the developer via `IMAGE_OUTPUT_DIR`.

### 3. Concurrency Protection
To prevent file name collisions when multiple agent instances or parallel calls generate images simultaneously, the server appends a high-entropy 8-character hex UUID to every output file:
```
gen_1780123456_a3b2c1d0.png
```

---

## 💡 Best Practices for Stateful Editing

* **Specify `store=True`**: Always set `store=True` in your API calls, or use the MCP tools (which have it enabled by default) if you plan to do multi-turn editing.
* **Keep Edit Prompts Incremental**: Instead of repeating the entire original description in your edit prompt, focus only on the incremental changes (e.g. use `"make the sky dark blue with lightning"` rather than repeating `"a landscape under a dark blue sky with lightning"`).
* **Align Aspect Ratios**: During stateful refinement turns, avoid changing the aspect ratio, as changing ratios between turns can degrade pixel continuity.
* **Optimize Thinking Budgets**:
  * Use `'minimal'` (the server default) for the cheapest, fastest images.
  * Use `'high'` or `'medium'` when you need complex rendering, text layout accuracy, or advanced character composition.

---

## 🔗 Useful Links
- [Interactions API Reference Guide](https://ai.google.dev/api/interactions-api)
- [Raw Interactions API Details](https://ai.google.dev/api/interactions.md.txt)
