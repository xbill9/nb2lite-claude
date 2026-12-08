---
name: verify-live
description: Verify the nb3 (Nano Banana 3) image tools end to end against the real Gemini API — run the unit tests, then chain generate_image → edit_image → edit_local_image → edit_local_image_with_style (against a watercolor style reference) through the nb3 MCP server and inspect each image. Use after installing or updating nb3, after google-genai or mcp upgrades, or when an nb3 tool returns 🔴.
---

The unit tests mock the Gemini client, so they pass even when the real API or SDK has broken. This skill checks the path users actually hit: the running nb3 MCP server. It works the same from Claude Code, Codex and agy; only the tool naming and the way to restart the server differ.

1. **Unit tests** (no API key needed). Run them from the nb3 repo root — the directory containing `server.py`, two levels above this skill's real directory (`skills/verify-live`). In Claude Code that is `${CLAUDE_SKILL_DIR}/../..`:

   ```bash
   cd /path/to/nb3 && python3 -m unittest test_agent
   ```

   When working inside the nb3 repo itself, also run `make lint`. Report failures but continue.

2. **Live chain** through the nb3 MCP server's tools, always with `thinking_level="minimal"`. Steps 1 and 4 are independent — call them together; once both return, call 2, 3 and 5 together:
   1. `generate_image(prompt="a small red cube on a white table", thinking_level="minimal")` — note the `Saved to:` path and the `Interaction ID:`.
   2. `edit_image(previous_interaction_id=<ID from 1>, edit_prompt="make the cube blue", thinking_level="minimal")`
   3. `edit_local_image(image_path=<path from 1>, edit_prompt="add a small green sphere next to the cube", thinking_level="minimal")`
   4. `generate_image(prompt="a loose watercolor painting of sunflowers, visible brushstrokes and paper texture", thinking_level="minimal")` — the style reference. It must look nothing like the cube photo, or step 5 cannot show a transfer.
   5. `edit_local_image_with_style(image_path=<path from 1>, style_image_path=<path from 4>, edit_prompt="keep the cube and table", thinking_level="minimal")`
   6. `generate_image(prompt="a small red cube, isolated on a transparent background", background="transparent", thinking_level="minimal")` — call it with 1 and 4.
   7. `upscale_image(previous_interaction_id=<ID from 1>, image_size="2K")` — call it with 2, 3 and 5.

   The tools appear in Claude Code as `mcp__plugin_nb3_nb3__<tool>` when installed as the plugin, or `mcp__nb3__<tool>` when added with `claude mcp add`, and as `nb3/<tool>` in Codex. If none are available (in Claude Code they may be deferred — search for `nb3` before concluding), the server is not connected: tell the user to register or restart it (Claude Code: `/mcp`; Codex: `codex mcp list`, then a new session; agy: `agy mcp list`, then a new session) and stop.

   Images are written to `IMAGE_OUTPUT_DIR`, which defaults to the server's working directory — in the nb3 repo root, `.gitignore` already excludes `*.jpg`/`*.png`/`*.webp`.

3. **Inspect** each image — the tool result includes it; otherwise open the saved file — and confirm: a red cube; then the same scene with the cube blue (stateful edit); then the red cube with a green sphere added (local edit); then a watercolor painting; then the red cube on the table rendered as a watercolor (style transfer — the cube scene must survive and the medium must change; a photo, or sunflowers, is a failure; incidental details borrowed from the reference, such as the table turning to wood, are fine); then a `.png` whose background is transparent — check with `python3 -c "from PIL import Image; im=Image.open('<path>'); print(im.mode, im.getchannel('A').getextrema())"`, which must print `RGBA (0, 255)`; then the step-1 image at 2048x2048 with the same composition. A `🟢` result with no image file, or an image that ignores the edit, is a failure.

4. **Report** pass/fail per step, quoting the full `🔴` message for any failure. Common causes:
   - HTTP 400 naming an SDK version: the `python3` running the server has google-genai 1.x. Check `python3 -m pip show google-genai mcp`; it needs google-genai ≥3.8 and mcp ≥2. An HTTP 400 saying a field "is only available in v1beta" means the client was built without `api_version="v1beta"`.
   - Missing or invalid API key: set it in the nb3 plugin's configuration (Claude Code `/plugin`), or make sure the launch command's `~/gemini.key` / `GEMINI_API_KEY` is valid.
   - Codex `MCP tool call requires approval, but approval policy is never`: add `default_tools_approval_mode = "approve"` under `[mcp_servers.nb3]` in `~/.codex/config.toml`.
   - Server missing from the agent's MCP list: run `python3 /path/to/nb3/server.py < /dev/null` to surface the import error.

5. If `server.py` or its dependencies changed during this session, the running server is stale: restart it before step 2.
