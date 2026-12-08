# 🌌 NB3 Agent

[![Model: gemini-nano-banana-3](https://img.shields.io/badge/Model-gemini--nano--banana--3-orange.svg)](#)
[![API: Interactions API](https://img.shields.io/badge/API-Interactions%20API-blue.svg)](GEMINI.md)
[![Protocol: MCP](https://img.shields.io/badge/Protocol-MCP-green.svg)](#)

This repository contains a high-performance Model Context Protocol (MCP) server for interacting with **Nano Banana 3** (`gemini-nano-banana-3`), Google's Gemini image generation and editing model (December 2026). The server runs it at its cheapest settings by default: 1K output ($0.0336 per image at standard pricing) and `minimal` thinking. It also exposes two Nano Banana 3 additions: transparent RGBA PNG output and direct upscaling to 2K, 4K or 8K.

The earlier Nano Banana 2.1 version of this server is git tag `nb21-v0.2.0`; see [docs/nb3-vs-older](docs/nb3-vs-older) for a measured comparison of Nano Banana 3 with 2.1, 2, 2 Lite and Pro.

`gemini-nano-banana-3` supports the stateful **Interactions API**, allowing AI agents and developers to iteratively edit, refine, and transform images using natural language within a single context session.

---

## ✨ Features

- 💲 **Cheapest Settings by Default**: Every call requests `image_size: "1K"`, the smallest size NB3 accepts, and defaults to `thinking_level: "minimal"`.
- 🫥 **Transparent Backgrounds**: `background="transparent"` returns an RGBA PNG cut-out; editing a transparent PNG keeps its alpha.
- 🔍 **Upscaling**: `upscale_image` enlarges a finished image to `2K` ($0.0504), `4K` ($0.113) or `8K` ($0.3402) without changing its composition.
- 🔄 **Stateful Multi-Turn Edits**: Maintain pixel and contextual continuity across multiple edits using interaction IDs.
- 🎨 **Inline Local Image Modding**: Upload existing images in-line via Base64 and describe your edits directly.
- 🧠 **Thinking Budgets**: Adjust latency vs. quality with configurable reasoning steps (`minimal` default, `medium`, `high`).
- ✍️ **Enhanced Text & i18n**: Advanced text rendering in English and 25+ other languages.
- 📂 **Concurrent File Management**: Thread-safe image saving with UUID-appended unique file naming and custom output folders.

---

## ⚙️ Environment Configuration

The MCP server checks the following environment variables on startup and execution:

| Variable | Type | Description | Default |
| :--- | :--- | :--- | :--- |
| `NB3_GEMINI_API_KEY` | `str` | API key set by the Claude Code plugin's config; checked first. | *Optional* |
| `GEMINI_API_KEY` | `str` | API Key used to authenticate with the Gemini API. | *Required (or fallback)* |
| `GOOGLE_API_KEY` | `str` | Fallback API Key used if `GEMINI_API_KEY` is not defined. | *Optional* |
| `GEMINI_MODEL_NAME` | `str` | Overrides the default model used for interactions. | `"gemini-nano-banana-3"` |
| `IMAGE_OUTPUT_DIR` | `str` | Sets the local directory where generated/edited images are stored. | `"."` (current directory) |

---

## 🧩 Claude Code Plugin

This repo is also a Claude Code plugin marketplace named `nb3`. It bundles the MCP server, the `nb3` usage skill and `/verify-live`. Its tools appear as `mcp__plugin_nb3_nb3__<tool>`, so it can sit next to the `nb2lite` plugin.

```bash
pip install -r requirements.txt          # google-genai>=3.8, mcp>=2
claude plugin marketplace add /path/to/nb2lite-claude
claude plugin install --scope user nb3@nb3
```

Set the Gemini API key with `/plugin configure nb3@nb3`, or run `make install`, which reinstalls from the working tree and applies the key from `~/gemini.key` when it exists.

---

## 🚀 Getting Started

### 1. Prerequisites

Ensure you have Python 3.10+ installed. Install the required dependencies using the [Makefile](Makefile) or pip:

```bash
make install
# or
pip install -r requirements.txt
```

### 2. Configure Environment

You can configure your credentials interactively or reuse an existing key file using the helper script:

```bash
# Set up environment and export credentials
source set_env.sh
```

> [!NOTE]
> The `set_env.sh` script automatically reads your key from `~/gemini.key` if it exists. If not, it prompts you for the key, stores it securely in `~/gemini.key` for persistence across sessions, and exports both `GEMINI_API_KEY` and `GOOGLE_API_KEY` (fallback).

---

## 🤖 MCP Server Integration

The MCP server (`mcp>=2` `MCPServer`) defined in [server.py](server.py) exposes `gemini-nano-banana-3` directly to your AI agents or assistants as tools.

### Run the Server

You can run the server locally or in development mode using:

```bash
make run
# or run with MCP dev tools
mcp dev server.py
```

### 🛠️ Exposed Tools

The server is built on the `mcp>=2` `MCPServer` API:

- **Async tools** use the async Gemini client (`client.aio.interactions.create`), so parallel calls don't block each other.
- **v1beta**: the client uses the v1beta API, which the `background` field and the upscale task require.
- **Typed arguments**: `aspect_ratio`, `thinking_level`, `background` and `image_size` are published as JSON-schema enums, so invalid values are rejected before any API call.
- **Tool titles and annotations**: image tools are marked as calling an external service and never overwriting files; `get_help` is marked read-only.
- **Results**: each image tool returns the 🟢/🔴 status text, the image itself, and structured content (`interaction_id`, `saved_to`, `mime_type`, `model`, `image_size`, `thinking_level`, `background`) matching a published output schema. Failures set `isError`.
- **Server metadata**: name `nb3`, title, version and usage instructions are sent on `initialize`.

#### 1. `generate_image`
Generates a 1K resolution image from a text prompt and saves it locally.

* **Arguments**:
  - `prompt` (`str`): The natural language description of the image.
  - `aspect_ratio` (`str`): Supported: `1:1`, `16:9`, `9:16`, `4:3`, `3:4` (Default: `"1:1"`).
  - `thinking_level` (`str`): Configurable thinking budget: `minimal`, `medium`, `high` (Default: `"minimal"`).
* **Usage Example**:
  ```python
  # Tool Call
  generate_image(
      prompt="A futuristic cyberpunk kitchen cooking noodles",
      aspect_ratio="16:9",
      thinking_level="high",
  )
  ```

#### 2. `edit_image`
Iteratively refines or modifies an existing image while preserving pixel and contextual continuity.

* **Arguments**:
  - `previous_interaction_id` (`str`): The unique ID returned from the previous generation or edit.
  - `edit_prompt` (`str`): Natural language description of what to change or add in the image.
  - `thinking_level` (`str`): Configurable thinking budget: `minimal`, `medium`, `high` (Default: `"minimal"`).
* **Usage Example**:
  ```python
  # Tool Call
  edit_image(
      previous_interaction_id="int_abc123xyz",
      edit_prompt="add a neon green glowing sign saying 'RAMEN' on the wall",
      thinking_level="high",
  )
  ```

#### 3. `edit_local_image`
Uploads a local image file in-line via Base64 and applies edits described in natural language.

* **Arguments**:
  - `image_path` (`str`): Absolute or relative path to the local image file.
  - `edit_prompt` (`str`): Natural language description of how to edit or modify the image.
  - `aspect_ratio` (`str`): Supported: `1:1`, `16:9`, `9:16`, `4:3`, `3:4` (Default: `"1:1"`).
  - `thinking_level` (`str`): Configurable thinking budget: `minimal`, `medium`, `high` (Default: `"minimal"`).
* **Usage Example**:
  ```python
  # Tool Call
  edit_local_image(
      image_path="./my_sketch.png",
      edit_prompt="Render this hand-drawn sketch as a high-fidelity 3D model",
      aspect_ratio="4:3",
  )
  ```

#### 4. `edit_local_image_with_style`
Redraws a local image in the style of a second local image, keeping the first image's subject and composition.

* **Arguments**:
  - `image_path` (`str`): The image whose subject to keep.
  - `style_image_path` (`str`): The image whose style to borrow.
  - `edit_prompt` (`str`): Extra direction; may be short.
  - `aspect_ratio` (`str`): Supported: `1:1`, `16:9`, `9:16`, `4:3`, `3:4` (Default: `"1:1"`).
  - `thinking_level` (`str`): Configurable thinking budget: `minimal`, `medium`, `high` (Default: `"minimal"`).

Tools 1 to 4 also take `background` (`auto` default, `opaque`, `transparent`). `transparent` returns an RGBA PNG; say "isolated on a transparent background" in the prompt and do not name a background colour.

#### 5. `upscale_image`
Enlarges one image, keeping its composition and aspect ratio. No prompt is sent; the model writes its own.

* **Arguments**:
  - `previous_interaction_id` (`str`) **or** `image_path` (`str`): exactly one.
  - `image_size` (`str`): `2K` (default), `4K` or `8K`. `8K` needs a 2K-or-larger input, so take a 1K image to `2K` first.

---

## 🛠️ Development & Commands

Use the [Makefile](Makefile) to streamline common workflows:

| Command | Description |
| :--- | :--- |
| `make install` | Installs Python requirements. |
| `make run` | Starts the MCP server on stdio. |
| `make test` | Runs the full suite of agent integration tests. |
| `make lint` | Performs style, formatting, and static type checking (`ruff`, `mypy`). |
| `make validate` | Runs `claude plugin validate` on the plugin manifest. |
| `make check` | Runs lint, test and validate. |
| `make clean` | Cleans up local Python cache files. |

---


---

## 📚 Documentation

- [GEMINI.md](GEMINI.md) - Complete Interactions API developer guide, Python SDK walkthrough, and raw API specifications.
