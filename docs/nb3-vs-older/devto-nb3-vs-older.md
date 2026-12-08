---
title: "Nano Banana 3: What Changed? What's New?"
published: false
description: "Nano Banana 3 bills $0.0336 per 1K image, the same as 2.1, and printed only the requested poster text in 8 of 10 runs against 0 of 10 for Nano Banana 2 and 2 Lite. Of the five models tested, only it accepted transparent PNGs, upscaling, layered SVG and 8K."
tags: gemini, ai, mcp, benchmark
cover_image: https://raw.githubusercontent.com/xbill9/nb2lite-claude/main/docs/nb3-vs-older/devto-cover.d1bfec2f.jpg
---

Nano Banana 3 bills $0.0336 per 1K image, the same as Nano Banana 2.1 and 2 Lite, half the $0.0672 of Nano Banana 2 and a quarter of the $0.1344 of Nano Banana Pro. Of the four models run at `minimal` thinking, it is the only one that still thinks: a median 404 thinking tokens per call, which raised its mean call to $0.03679 against $0.0339 for 2.1.

On posters it printed exactly the requested text in 8 of 10 runs. Nano Banana 2 and 2 Lite managed 0 of 10 each, 2.1 6 of 10 and Pro 10 of 10. It returned a new image in a median 7.59 seconds: faster than 2 and Pro, slower than Lite, and within run-to-run noise of 2.1 once twelve tests are corrected together.

It is also the only model of the five that accepted a transparent background, an upscale, a layered SVG or an 8K image. The other four answered each request with an HTTP 400 that names the feature.

This article provides a step by step comparison of Nano Banana 3 with four older Nano Banana models, through the nb3 MCP server: a Python Model Context Protocol server for Claude Code that generates and edits images with Gemini's stateful Interactions API at 1K and minimal thinking, and now cuts out and upscales them.

https://github.com/xbill9/nb2lite-claude

---

#### The Decision Flow

1. **Need a transparent PNG, a layered SVG, an upscale or 8K?** Use **Nano Banana 3**. None of the four older models tested accepted any of them.
2. **Lettering you specified, at the lowest price?** Use **Nano Banana 3**: 8 of 10 posters exact at $0.0336. **Pro** went 10 of 10 at four times the price per image.
3. **No lettering, and speed matters most?** Use **Nano Banana 2 Lite**: a median 3.44 seconds at $0.0336.
4. **Already on Nano Banana 2?** Nano Banana 3 costs half as much per 1K image, printed 8 of 10 posters exact against 0 of 10, and answered faster.

---

#### The Findings

**Three of the five bill the same per image.** Every one of the 175 images came back as 1,120 image tokens. At $30 per million, Nano Banana 3, 2.1 and 2 Lite charge $0.0336 an image; Nano Banana 2 bills image tokens at $60 per million ($0.0672) and Pro at $120 ($0.1344).

**Nano Banana 3 thinks at minimal.** 2.1, 2 and Lite reported zero thinking tokens at `minimal`. Nano Banana 3 reported a median 404 per call, from 193 to 854, billed at the $7.50 per million text rate. Pro, run at `low`, its lowest level, reported a median 179. Mean cost per call:

| Model | Per 1K image | Mean per call | Median seconds |
| :--- | :--- | :--- | :--- |
| Nano Banana 3 | $0.0336 | $0.03679 | 7.59 |
| Nano Banana 2.1 | $0.0336 | $0.0339 | 8.32 |
| Nano Banana 2 | $0.0672 | $0.0673 | 8.9 |
| Nano Banana 2 Lite | $0.0336 | $0.03365 🥇 | 3.44 🥇 |
| Nano Banana Pro | $0.1344 | $0.13682 | 12.31 |

**Speed.** Paired prompt by prompt, the median ratio of Nano Banana 3's time to the other model's was 0.81 against Nano Banana 2, 0.62 against Pro and 2.1 against Lite. All three hold after a Holm correction across the twelve reported tests. Against 2.1 the ratio is 0.89 (p = 0.0106, Holm-corrected 0.074), inside the noise.

**Lettering.** The poster prompt named two pieces of text, "NANO BANANA" and "OPEN 9-5". A poster is exact when it carries those once each and no other words:

| Model | Poster exact | Map exact | Extra words, map | Phrases present |
| :--- | :--- | :--- | :--- | :--- |
| Nano Banana 3 | 8 of 10 | 0 of 10 | 3 | 20 of 20 |
| Nano Banana 2.1 | 6 of 10 | 1 of 10 | 4 | 20 of 20 |
| Nano Banana 2 | 0 of 10 | 0 of 10 | 14 | 19 of 20 |
| Nano Banana 2 Lite | 0 of 10 | 0 of 10 | 14 | 19 of 20 |
| Nano Banana Pro | 10 of 10 🥇 | 1 of 10 | 4 | 20 of 20 |

Nano Banana 2 and 2 Lite added lines such as "FRESH LOCAL PRODUCE" and "LOCALLY GROWN"; one Lite poster spelled the title "BANANNA", and one Nano Banana 2 map split "LIGHT HOUSE". On the same 20 prompts, Nano Banana 3 was exact where Nano Banana 2 was not 8 times, and the reverse 0 times (p = 0.0078); the same split holds against Lite. Holm puts both at p = 0.070. Against 2.1 the split is 3 to 2, and against Pro 0 to 3.

![Round 1 of the benchmark: the poster (top) and the treasure map (bottom) from Nano Banana 3, 2.1, 2, 2 Lite and Pro. Nano Banana 2 and 2 Lite add slogans to the poster; every model adds titles or labels to the map.](https://raw.githubusercontent.com/xbill9/nb2lite-claude/main/docs/nb3-vs-older/posters-maps.5e95a0e6.jpg)

**Maps still collect extra words.** Every model added words to at least 9 of its 10 maps, such as "TREASURE ISLAND", "X MARKS THE SPOT" or "1 MILE". Nano Banana 3 added a median 3 words, 2.1 and Pro 4, Nano Banana 2 and Lite 14.

**Edits held on all five.** Each model turned a yellow banana blue in 5 of 5 stateful edits. How much Nano Banana 3's edit changed the rest of the picture differed from each other model's by no more than the noise (smallest p = 0.0625 before correction).

**Four features, one model.** `features.py` sent the same four requests to each model:

| Request | Nano Banana 3 | 2.1, 2, 2 Lite, Pro |
| :--- | :--- | :--- |
| `background: "transparent"` | RGBA PNG, alpha 0 to 255 | 400: Transparent image generation is not supported by this model. |
| `task: "upscale"` to 2K | 2048x2048 from a 1K image | 400: image_config.task UPSCALE is not supported |
| `task: "svg_layering"` | SVG with live `<text>` plus a PNG preview | 400: image_config.task SVG_LAYERING is not supported |
| `image_size: "8K"` | 8192x8192 in 27.11 s | 400: Unsupported image_size '8K' |

![Nano Banana 3 output from the four feature requests: a banana cut out onto a transparent background, the preview of a layered SVG badge, a 1K banana and the same banana upscaled to 2K.](https://raw.githubusercontent.com/xbill9/nb2lite-claude/main/docs/nb3-vs-older/nb3-features.38aa9a67.jpg)

**What to do with it.**

- 🟢 Nano Banana 3 for new work at 1K: 2.1's price per image, 8 of 10 posters exact against 0 of 10 for 2 and Lite, and the only cut-outs and upscales of the five.
- 🟢 Lite where nothing is lettered and the wait matters: 3.44 seconds.
- ⚠️ Pro for lettering that must be exact: 10 of 10 posters, at $0.1344 an image and 12.31 seconds.
- ❌ Nano Banana 2 at 1K: twice 3's price, slower, and 0 of 10 posters exact.

---

#### What Was Measured

| | Value |
| :--- | :--- |
| Models | `gemini-nano-banana-3`, `gemini-nano-banana-2.1`, `gemini-3.1-flash-image`, `gemini-3.1-flash-lite-image`, `gemini-3-pro-image` |
| Settings | 1K, 1:1, `minimal` thinking (Pro: `low`), v1beta, one call at a time |
| Calls per model | 35: poster and map 10 each, banana, desk and blue edit 5 each |
| Order | the five models rotate one place every round |
| Text grading | `gemini-3.5-flash` reads each image; code counts the words |

Median seconds by prompt:

| Prompt | Nano Banana 3 | 2.1 | 2 | Lite |
| :--- | :--- | :--- | :--- | :--- |
| Poster | 7.77 | 8.26 | 8.63 | 3.39 |
| Map | 7.6 | 8.69 | 8.92 | 3.79 |
| Banana | 6.13 | 6.88 | 9.96 | 3.19 |
| Desk, eight objects | 7.79 | 8.24 | 8.94 | 3.4 |
| Edit to blue | 7.75 | 8.6 | 8.38 | 4.25 |

Pro's medians were 12.31, 12.67, 11.23, 12.39 and 12.59 seconds on the same five prompts.

---

#### At This Point You Should Have…

- Claude Code, and `python3` with `google-genai` 3.8 or later, `mcp` 2.x, Pillow and SciPy
- A Gemini API key on the paid tier: Nano Banana 3 has no free tier
- The repository cloned: `gh repo clone xbill9/nb2lite-claude`

---

#### Step 1 — Install the nb3 Plugin

The repository is a Claude Code plugin marketplace. `make install` validates it, installs the plugin and applies the key from `~/gemini.key`:

```
make install
```

```
✔ Validation passed
Installing plugin "nb3@nb3"...✔ Successfully installed plugin: nb3@nb3 (scope: user)
gemini_api_key set from /home/xbill/gemini.key
```

After a restart the server is connected:

```
claude mcp list | grep nb3
```

```
plugin:nb3:nb3: python3 /home/xbill/nb2lite-claude/server.py - ✔ Connected
```

---

#### Step 2 — Cut Out a Sticker

The four drawing tools take a `background` argument. `transparent` asks Nano Banana 3 for an RGBA PNG:

```
generate_image(prompt="A cartoon banana mascot sticker with a thick white outline, isolated on a transparent background", background="transparent", thinking_level="minimal")
```

```
{"saved_to":"/home/xbill/nb2lite-claude/gen_1796753089_d4470616.png","mime_type":"image/png","model":"gemini-nano-banana-3","image_size":"1K","thinking_level":"minimal","background":"transparent"}
```

Pillow confirms the cut-out:

```
plugin-run/gen_1796753089_d4470616.png (1024, 1024) RGBA (0, 255) fully transparent 71.6%
```

---

#### 🔎 Tip: Transparency and Upscaling Need v1beta

The Gemini API's v1 endpoint refuses both fields with HTTP 400: `The field 'background' at 'response_format' is only available in v1beta.` The nb3 server builds its client with `http_options={"api_version": "v1beta"}`, so every tool, old and new, goes through v1beta.

---

#### Step 3 — Upscale It

`upscale_image` takes an interaction ID or a file and a target of `2K`, `4K` or `8K`. It sends no text, no aspect ratio and no thinking level, because the upscale task refuses text and ignores thinking:

```
upscale_image(previous_interaction_id="v1_Chd1RVlZYTVMUE5PWGw1Tm9QMjVXSjhBNBIXdUVZWWE1TFBOT1hsNU5vUDI1V0o4QTQ", image_size="2K")
```

```
plugin-run/upscale_1796753100_8ee09d06.png (2048, 2048) RGBA (0, 255) fully transparent 72.2%
```

The sticker came back at 2048x2048 with its transparency intact. A 2K image bills $0.0504, 4K $0.113 and 8K $0.3402; 8K needs a 2K-or-larger input, so a 1K image goes to 2K first.

---

#### Step 4 — Run the Benchmark

`bench.py` sends all five models the same prompts at 1K and 1:1, one call at a time, rotating which model goes first each round:

```
python3 bench.py
```

```
{"model": "nb3", "test": "text", "rep": 1, "seconds": 8.382, "error": null}
{"model": "nb21", "test": "text", "rep": 1, "seconds": 8.576, "error": null}
{"model": "nb2", "test": "text", "rep": 1, "seconds": 8.105, "error": null}
```

Every call is saved with its token counts. The first Nano Banana 3 poster:

```
{"model": "nb3", "test": "text", "rep": 1, "seconds": 8.358, "image_tokens": 1120, "thought_tokens": 423, "total_output_tokens": 1120}
```

All 175 calls returned an image.

---

#### 🔎 Tip: Pro Has No Minimal

Nano Banana 3 and 2.1 accept `minimal`, `medium` and `high`; Nano Banana 2 and Lite accept `minimal` and `high`. Pro refuses `minimal` with `Allowed values are: low, high.`, so the benchmark runs each model at its lowest accepted level.

---

#### Step 5 — Read and Grade the Text

`transcribe.py` hands each poster and map to `gemini-3.5-flash`, which lists every piece of visible text. Every match and count happens in code:

```
python3 transcribe.py
```

```
img/text_nb3_r01.jpg ["NANO", "BANANA", "OPEN 9-5"]
img/text_nb2_r01.jpg ["NANO BANANA", "NANO BANANA", "STAND", "FRESH LOCAL PRODUCE", "ORGANIC * ROADSIDE STAND", "OPEN 9-5"]
```

`grade.py` marks a poster or map **exact** when every requested phrase appears once and no other word does, and pairs Nano Banana 3 with each older model run by run:

```
python3 grade.py
```

```
{"b_nb3_only": 8, "c_other_only": 0, "n_pairs": 20, "p_exact": 0.0078125}
```

`audit_stats.py` prices every call from its token counts and applies Holm across the twelve paired tests:

```
python3 audit_stats.py
```

```
  "nb3_vs_nb21.all_generate_seconds_wilcoxon": {
   "p": 0.010598260909318924,
   "p_holm": 0.074188,
   "holds_at_0_05": false
  },
```

---

#### 🔎 Tip: Ten Posters Find Only Large Gaps

Before correction, ten paired runs tell 8 of 10 from 0 of 10 apart (p = 0.0078); after Holm across the twelve tests that gap sits at p = 0.070. At a rate near 60 percent, two models measured ten times each can differ by 61.38 points before the gap is bigger than the run-to-run noise, so 8 of 10 cannot be told from 6 of 10 or 10 of 10. Nano Banana 3, 2.1 and Pro sit together on lettering here.

---

#### Compare and Contrast

| | Nano Banana 3 | Nano Banana 2.1 | Nano Banana 2 Lite | Nano Banana Pro |
| :--- | :--- | :--- | :--- | :--- |
| Output sizes | 1K, 2K, 4K, 8K 🥇 | 1K, 2K, 4K | 1K | 1K, 2K, 4K |
| Per 1K image | $0.0336 | $0.0336 | $0.0336 | $0.1344 |
| Thinking at lowest level | median 404 tokens | 0 | 0 | median 179 |
| Median new image | 7.59 s | 8.32 s | 3.44 s 🥇 | 12.31 s |
| Poster exact | 8 of 10 | 6 of 10 | 0 of 10 | 10 of 10 🥇 |
| Transparency, upscale, SVG | yes 🥇 | no | no | no |

Nano Banana 2 (`gemini-3.1-flash-image`) bills $0.0672 per 1K image, took a median 8.9 seconds and printed 0 of 10 posters exact.

---

#### So, Which One?

Default to Nano Banana 3. It costs what 2.1 costs per image, its poster lettering could not be told apart from 2.1's or Pro's in ten runs, and it was the only one of the five that made transparent PNGs, layered SVGs, upscales and 8K. Pick Lite for unlettered drafts where three seconds matter, and Pro when poster text must be exact and four times the price is acceptable. At 1K, Nano Banana 2 cost twice as much as Nano Banana 3 and ran slower.

---

#### Summary

The goal of this article was to place Nano Banana 3 among four older Nano Banana models, for an MCP image server running at 1K and the lowest thinking level. The key to the solution was sending all five models the same prompts and feature requests and grading the results in code. The results were:

- 🟢 Nano Banana 3 bills $0.0336 per 1K image, the same as 2.1 and Lite, half of Nano Banana 2 and a quarter of Pro.
- 🟢 Only Nano Banana 3 accepted transparent backgrounds, upscaling, layered SVG and 8K; the other four returned HTTP 400 for each.
- ⚠️ Nano Banana 3 printed exactly the requested poster text in 8 of 10 runs; Nano Banana 2 and Lite in 0 of 10. Over the 20 paired posters and maps, p = 0.0078, Holm-corrected 0.070.
- 🟢 Nano Banana 3 was faster than Nano Banana 2 and Pro, and Lite faster still, all after Holm correction.
- ⚠️ Nano Banana 3 thinks at `minimal`: a median 404 thinking tokens, a mean call of $0.03679 against 2.1's $0.0339.
- ❌ Maps from every model carried extra words: at best 1 of 10 exact.

Scope: one session on 2026-12-08 from one Linux machine, the Gemini API's standard tier through the Interactions API on v1beta, google-genai 3.8.0, 1K at 1:1, one call at a time. Nano Banana 3, 2.1, 2 and Lite ran at `minimal` thinking and Pro at `low`. Each model ran 35 calls; the first round's poster, map and banana and its five edits ran minutes after the rest. Times include the network and move with Google's load. Text was read by `gemini-3.5-flash` and graded in code; the reader can correct a misspelling, so spelling is only partly checked. Twelve paired tests were corrected together with Holm. Costs bill image, text and thinking tokens at Google's listed standard prices. Each feature request ran once per model. The original Nano Banana, `gemini-2.5-flash-image`, was not run.

The strategy for choosing a Gemini image model for an MCP server was validated with an incremental step by step approach.

---

#### References

- [nb2lite-claude on GitHub: the nb3 plugin and MCP server](https://github.com/xbill9/nb2lite-claude)
- [This article's evidence: scripts, images and results](https://github.com/xbill9/nb2lite-claude/tree/main/docs/nb3-vs-older/evidence)
- [Nano Banana 3 announcement](https://blog.google/innovation-and-ai/models-and-research/gemini-models/nano-banana-3/)
- [Nano Banana 3 model page](https://aistudio.google.com/docs/models/gemini-nano-banana-3)
- [Nano Banana image generation guide](https://aistudio.google.com/docs/image-generation)
- [Model Context Protocol Python SDK](https://github.com/modelcontextprotocol/python-sdk)

Hope you enjoyed it!
