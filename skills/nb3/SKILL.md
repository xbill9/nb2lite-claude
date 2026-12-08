---
name: nb3
description: Generate, edit and restyle images with Nano Banana 3 (gemini-nano-banana-3) through the nb3 MCP server — text-to-image, multi-turn edits by interaction ID, edits of a local image file, style transfer from a reference image, transparent PNG cut-outs and upscaling to 2K, 4K or 8K. Use whenever the user asks to make, draw, render, generate, edit, change, restyle or "nano banana" an image, a cover image, an illustration, an icon or a picture, to apply one image's style to another, to make a transparent PNG, sticker or logo cut-out, or to upscale an image.
---

nb3 exposes Nano Banana 3 as MCP tools. They appear in Claude Code as `mcp__plugin_nb3_nb3__<tool>` when installed as the plugin, or `mcp__nb3__<tool>` when added with `claude mcp add`, (often deferred — search for `nb3` to load them before concluding they are missing) and as `nb3/<tool>` in Codex. If none are available, the server is not connected: tell the user to register or restart it (Claude Code: `/mcp`; Codex: `codex mcp list`, then a new session; agy: `agy mcp list`, then a new session) and stop.

## Pick the tool

| The user wants… | Tool |
| :--- | :--- |
| A new image from a description | `generate_image(prompt, aspect_ratio, thinking_level)` |
| A change to an image nb3 made earlier in this conversation | `edit_image(previous_interaction_id, edit_prompt, thinking_level)` |
| A change to an image file on disk (a photo, a screenshot, an image from another tool) | `edit_local_image(image_path, edit_prompt, aspect_ratio, thinking_level)` |
| An image file redrawn in the style of another image file | `edit_local_image_with_style(image_path, style_image_path, edit_prompt, aspect_ratio, thinking_level)` |
| A logo, icon, sticker or any cut-out with no background | any of the four tools above with `background="transparent"` |
| A bigger file of an image that is already right | `upscale_image(previous_interaction_id or image_path, image_size)` |
| The configuration (key status, model, output directory) | `get_help()` |

- **Prefer `edit_image` for follow-ups.** It continues the stored interaction, so the model keeps the subject, composition and style far more faithfully than re-uploading the file. Chain it: each result has a new `Interaction ID:`; pass the latest one to keep iterating, or an earlier one to branch from that version.
- `edit_image` has no `aspect_ratio`. To change the framing of an existing image, use `edit_local_image` on its saved path with the new ratio.
- In `edit_local_image_with_style`, `image_path` is the subject to keep and `style_image_path` is the look to borrow — not the other way round. The server already instructs the model to transfer style and keep the subject, so `edit_prompt` only needs extra direction (`"keep the background plain"`); it may be short.

## Arguments

- `aspect_ratio`: one of `1:1` (default), `16:9`, `9:16`, `4:3`, `3:4`. Match the destination: `16:9` for covers, banners and slides, `9:16` for phone/story, `1:1` for avatars and icons. Anything else returns 🔴 without calling the API.
- `thinking_level`: `minimal` (default, cheapest), `medium`, `high`. NB3 has no `low`; it returns 🔴. Keep `minimal` unless the image needs it: raise to `medium` or `high` for dense compositions, legible text in the image, or precise layouts. Thinking tokens are billed.
- Output size of the four drawing tools is fixed at `1K`, the smallest NB3 accepts ($0.0336 per image at standard pricing). For a larger file, finish the image at 1K, then call `upscale_image`: `2K` $0.0504, `4K` $0.113, `8K` $0.3402. `8K` needs a 2K-or-larger input, so take a 1K image to `2K` first, then to `8K`. Upscale only when a bigger file is asked for.
- `background`: `auto` (default), `opaque`, `transparent`. `transparent` returns an RGBA PNG; describe the subject as "isolated on a transparent background" and do not name a background colour ("on white" fights the cut-out). Editing a transparent PNG with `edit_local_image` keeps its alpha unless you pass `opaque`.
- Paths: pass absolute paths, or paths relative to the **server's** working directory (not necessarily yours). The image type is guessed from the extension, and anything unrecognised is sent as PNG, so only pass real image files.

## Prompts

Describe the image, not the request: subject, setting, composition, medium or photographic style, lighting, palette. Put any text that must appear in the image in quotes and keep it short — long text is the likeliest to come out misspelled. For edits, say what changes and, when it matters, what must stay (`"make the jacket red; keep the face and pose unchanged"`).

## Results

Every image tool returns the status text below, the image itself (so it shows up in the tool result), and structured fields `interaction_id`, `saved_to`, `mime_type`, `model`, `image_size`, `thinking_level` and `background`. Failures are flagged as errors and never raise:

- `🟢 Image successfully saved!` with `Saved to: <absolute path>` and `Interaction ID: <id>`. Files land in `IMAGE_OUTPUT_DIR` (default: the server's working directory) as `<prefix>_<timestamp>_<hex>.<jpg|png|webp>`. Move or rename the file if the user wants it somewhere specific.
- `🟢 Interaction completed successfully.` with only an ID means the model answered without an image — usually it refused or misread the prompt. Rephrase and retry once; then report it.
- `🔴 …` is a failure; quote it to the user. Invalid argument messages list the allowed values. API-key, HTTP 400 or SDK errors mean the setup is broken — suggest the `verify-live` skill to diagnose.

**Look at the returned image** before reporting success; open the saved file if the result did not show it. Check it actually shows what was asked (the edit applied, the subject preserved, text spelled right); if not, make a corrective `edit_image` call rather than presenting a wrong image. Tell the user the path and the interaction ID, so they can ask for further edits.

Generation calls the paid Gemini API. Make one image per request unless the user asks for variations, and do not loop retries.
