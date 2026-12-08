"""NB3: an MCP server for Nano Banana 3 (gemini-nano-banana-3).

Generates and edits images through Gemini's stateful Interactions API at the
model's cheapest settings: every new image is 1K and thinking defaults to minimal.
Nano Banana 3 adds native alpha transparency (the `background` argument) and
direct upsampling (the `upscale_image` tool), both of which need the v1beta API.
"""

import base64
import logging
import mimetypes
import os
import sys
import time
import uuid
from typing import Annotated, Any, Literal, cast, get_args

from google import genai
from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult, ImageContent, TextContent, ToolAnnotations
from pydantic import BaseModel, Field

__version__ = "0.3.0"

MODEL_NAME = os.environ.get("GEMINI_MODEL_NAME", "gemini-nano-banana-3")
# response_format.background and generation_config.image_config are v1beta-only.
API_VERSION = "v1beta"

# Nano Banana 3 constraints. 1K is the smallest output size it accepts
# ($0.0336/image) and "minimal" is its lowest thinking level; thinking tokens
# are billed, so both are the cheapest settings. Upscaling bills the output tier:
# 2K $0.0504, 4K $0.113, 8K $0.3402 per image.
AspectRatio = Literal["1:1", "16:9", "9:16", "4:3", "3:4"]
ThinkingLevel = Literal["minimal", "medium", "high"]
Background = Literal["auto", "opaque", "transparent"]
UpscaleSize = Literal["2K", "4K", "8K"]
SUPPORTED_ASPECT_RATIOS = set(get_args(AspectRatio))
SUPPORTED_THINKING_LEVELS = set(get_args(ThinkingLevel))
SUPPORTED_BACKGROUNDS = set(get_args(Background))
SUPPORTED_UPSCALE_SIZES = set(get_args(UpscaleSize))
IMAGE_SIZE = "1K"
DEFAULT_THINKING_LEVEL: ThinkingLevel = "minimal"

INSTRUCTIONS = (
    "Image generation and editing with Nano Banana 3, at 1K. "
    "Use generate_image for a new image, edit_image (with the latest interaction_id) "
    "for follow-up edits of an image this server made, edit_local_image for an image "
    "file on disk, and edit_local_image_with_style to redraw one image file in the "
    "style of another. Set background='transparent' for a cut-out RGBA PNG (logos, "
    "icons, stickers). upscale_image enlarges a finished image to 2K, 4K or 8K and "
    "costs more per image, so call it only when a larger file is asked for. Every "
    "call is billed; keep thinking_level at 'minimal' unless the image needs legible "
    "text or a dense layout."
)

mcp = MCPServer(
    "nb3",
    title="NB3 — Nano Banana 3",
    version=__version__,
    instructions=INSTRUCTIONS,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[logging.StreamHandler(sys.stderr)],
)
logger = logging.getLogger("nb3-agent")

# Global client reference, lazily initialized
client: genai.Client | None = None

# Tool annotations: each image tool calls the paid Gemini API (open world) and
# writes a new file without touching existing ones (not destructive).
IMAGE_TOOL = ToolAnnotations(
    read_only_hint=False,
    destructive_hint=False,
    idempotent_hint=False,
    open_world_hint=True,
)
HELP_TOOL = ToolAnnotations(
    read_only_hint=True, idempotent_hint=True, open_world_hint=False
)

# Shared argument types: Literal values become JSON-schema enums the client sees.
AspectRatioArg = Annotated[
    AspectRatio,
    Field(
        description="Output aspect ratio: 16:9 covers/banners, 9:16 phone, 1:1 icons."
    ),
]
ThinkingArg = Annotated[
    ThinkingLevel,
    Field(
        description="Thinking budget. 'minimal' is cheapest and fastest; raise to "
        "'medium' or 'high' for legible text or dense layouts."
    ),
]
BackgroundArg = Annotated[
    Background,
    Field(
        description="'transparent' returns an RGBA PNG cut-out (say 'isolated on a "
        "transparent background' and avoid naming a background colour); 'opaque' "
        "forces a filled background; 'auto' lets the model choose from the prompt."
    ),
]


class ImageResult(BaseModel):
    """Structured result of an image tool call."""

    interaction_id: str = Field(
        description="Pass to edit_image as previous_interaction_id."
    )
    saved_to: str | None = Field(
        description="Absolute path of the saved image, or null if none."
    )
    mime_type: str | None = Field(description="MIME type of the saved image.")
    model: str = Field(description="Gemini model that produced the result.")
    image_size: str = Field(description="Requested output size.")
    thinking_level: str = Field(description="Thinking level used.")
    background: str = Field(
        description="Requested background: auto, opaque, transparent."
    )


def _api_key() -> str | None:
    """Resolve the Gemini API key.

    NB3_GEMINI_API_KEY is set by the Claude Code plugin's userConfig. Plugin
    env values override the parent environment even when empty, so the plugin
    uses its own variable and an unset plugin key falls through to
    GEMINI_API_KEY / GOOGLE_API_KEY instead of blanking them.
    """
    return (
        os.environ.get("NB3_GEMINI_API_KEY")
        or os.environ.get("GEMINI_API_KEY")
        or os.environ.get("GOOGLE_API_KEY")
    )


def _get_client() -> genai.Client:
    """Lazily initialize or retrieve the Gemini client."""
    global client
    if client is None:
        api_key = _api_key()
        if not api_key:
            raise ValueError(
                "No Gemini API key: set the nb3 plugin's API key, or the "
                "GEMINI_API_KEY / GOOGLE_API_KEY environment variable, and restart the server."
            )
        client = genai.Client(
            api_key=api_key,
            http_options={"api_version": API_VERSION, "timeout": 300_000},
        )
    return client


def _validate_inputs(
    aspect_ratio: str | None = None,
    thinking_level: str | None = None,
    background: str | None = None,
) -> None:
    """Validate parameters against the Nano Banana 3 constraints.

    The JSON schema already restricts MCP callers; this covers direct calls.
    """
    if aspect_ratio and aspect_ratio not in SUPPORTED_ASPECT_RATIOS:
        raise ValueError(
            f"Unsupported aspect ratio '{aspect_ratio}'. "
            f"Supported ratios: {', '.join(sorted(SUPPORTED_ASPECT_RATIOS))}"
        )
    if thinking_level and thinking_level.lower() not in SUPPORTED_THINKING_LEVELS:
        raise ValueError(
            f"Unsupported thinking level '{thinking_level}'. "
            f"Supported levels: {', '.join(sorted(SUPPORTED_THINKING_LEVELS))}"
        )
    if background and background not in SUPPORTED_BACKGROUNDS:
        raise ValueError(
            f"Unsupported background '{background}'. "
            f"Supported values: {', '.join(sorted(SUPPORTED_BACKGROUNDS))}"
        )


def _get_image_data(image_path: str) -> dict:
    """Convert a local image file to a base64 Interactions API input part."""
    if not os.path.exists(image_path):
        raise FileNotFoundError(f"Image not found at path: {image_path}")

    mime_type, _ = mimetypes.guess_type(image_path)
    if not mime_type or not mime_type.startswith("image/"):
        if image_path.lower().endswith((".jpg", ".jpeg")):
            mime_type = "image/jpeg"
        elif image_path.lower().endswith(".webp"):
            mime_type = "image/webp"
        else:
            mime_type = "image/png"

    with open(image_path, "rb") as f:
        data_b64 = base64.b64encode(f.read()).decode("utf-8")

    return {"type": "image", "data": data_b64, "mime_type": mime_type}


def _save_image(interaction: Any, output_prefix: str) -> tuple[str, str, bytes] | None:
    """Save the interaction's output image; return (path, mime_type, bytes) or None."""
    image_output = getattr(interaction, "output_image", None)
    if not image_output:
        return None

    mime_type = getattr(image_output, "mime_type", "") or "image/jpeg"
    ext = "png" if "png" in mime_type else "webp" if "webp" in mime_type else "jpg"

    data = getattr(image_output, "data", None)
    if not data:
        raise ValueError("No image data found in output_image.")
    image_bytes = base64.b64decode(data) if isinstance(data, str) else data

    output_dir = os.environ.get("IMAGE_OUTPUT_DIR", ".")
    os.makedirs(output_dir, exist_ok=True)
    # UUID suffix keeps filenames unique under concurrent calls
    filename = f"{output_prefix}_{int(time.time())}_{uuid.uuid4().hex[:8]}.{ext}"
    path = os.path.abspath(os.path.join(output_dir, filename))
    with open(path, "wb") as f:
        f.write(image_bytes)
    return path, mime_type, image_bytes


def _handle_response(
    interaction: Any,
    output_prefix: str,
    thinking_level: str,
    image_size: str = IMAGE_SIZE,
    background: str = "auto",
) -> CallToolResult:
    """Save the image and build a result with text, the image itself, and structured data."""
    saved = _save_image(interaction, output_prefix)
    result = ImageResult(
        interaction_id=interaction.id,
        saved_to=saved[0] if saved else None,
        mime_type=saved[1] if saved else None,
        model=MODEL_NAME,
        image_size=image_size,
        thinking_level=thinking_level,
        background=background,
    )
    if saved is None:
        text = (
            f"🟢 Interaction completed successfully.\n"
            f"• Interaction ID: {interaction.id}\n"
            f"• Note: No direct image output was found in the response."
        )
        content: list[Any] = [TextContent(type="text", text=text)]
    else:
        path, mime_type, image_bytes = saved
        text = (
            f"🟢 Image successfully saved!\n"
            f"• Saved to: {path}\n"
            f"• Interaction ID: {interaction.id}"
        )
        content = [
            TextContent(type="text", text=text),
            ImageContent(
                type="image",
                data=base64.b64encode(image_bytes).decode("ascii"),
                mime_type=mime_type,
            ),
        ]
    return CallToolResult(
        content=content, structured_content=result.model_dump(mode="json")
    )


def _error(message: str) -> CallToolResult:
    return CallToolResult(
        content=[TextContent(type="text", text=f"🔴 {message}")], is_error=True
    )


async def _interact(
    output_prefix: str,
    failure: str,
    input: Any,
    thinking_level: str,
    aspect_ratio: str | None = None,
    previous_interaction_id: str | None = None,
    image_paths: tuple[str, ...] = (),
    background: str = "auto",
) -> CallToolResult:
    """Run one Interactions API call at the cheapest settings and package the result."""
    try:
        _validate_inputs(
            aspect_ratio=aspect_ratio,
            thinking_level=thinking_level,
            background=background,
        )
        parts = [_get_image_data(p) for p in image_paths]

        response_format: dict[str, Any] = {"type": "image", "image_size": IMAGE_SIZE}
        if aspect_ratio:
            response_format["aspect_ratio"] = aspect_ratio
        # "auto" is the API default; leaving it out keeps the request valid on
        # models without the field (GEMINI_MODEL_NAME set to an older model).
        if background != "auto":
            response_format["background"] = background
        level = thinking_level.lower()

        kwargs: dict[str, Any] = {}
        if previous_interaction_id:
            kwargs["previous_interaction_id"] = previous_interaction_id

        interaction = await _get_client().aio.interactions.create(
            model=MODEL_NAME,
            input=cast(Any, [*parts, input] if parts else input),
            response_format=cast(Any, response_format),
            generation_config=cast(Any, {"thinking_level": level}),
            store=True,
            **kwargs,
        )
        return _handle_response(
            interaction, output_prefix, level, background=background
        )
    except Exception as e:
        logger.exception(failure)
        return _error(f"{failure}: {e!s}")


ImageToolResult = Annotated[CallToolResult, ImageResult]


@mcp.tool(title="Generate image", annotations=IMAGE_TOOL)
async def generate_image(
    prompt: Annotated[
        str,
        Field(
            description="Describe the image: subject, setting, composition, style, lighting."
        ),
    ],
    aspect_ratio: AspectRatioArg = "1:1",
    thinking_level: ThinkingArg = DEFAULT_THINKING_LEVEL,
    background: BackgroundArg = "auto",
) -> ImageToolResult:
    """Generate a new 1K image from a text prompt and save it locally."""
    return await _interact(
        "gen",
        "Image generation failed",
        prompt,
        thinking_level,
        aspect_ratio,
        background=background,
    )


@mcp.tool(title="Edit image by interaction ID", annotations=IMAGE_TOOL)
async def edit_image(
    previous_interaction_id: Annotated[
        str, Field(description="Interaction ID returned by an earlier call.")
    ],
    edit_prompt: Annotated[
        str, Field(description="What to change, and what must stay the same.")
    ],
    thinking_level: ThinkingArg = DEFAULT_THINKING_LEVEL,
    background: BackgroundArg = "auto",
) -> ImageToolResult:
    """Edit an image this server made earlier, continuing its stored interaction."""
    return await _interact(
        "edit",
        "Editing failed",
        edit_prompt,
        thinking_level,
        previous_interaction_id=previous_interaction_id,
        background=background,
    )


@mcp.tool(title="Edit local image", annotations=IMAGE_TOOL)
async def edit_local_image(
    image_path: Annotated[
        str, Field(description="Path to the image file, absolute or server-relative.")
    ],
    edit_prompt: Annotated[
        str, Field(description="What to change, and what must stay the same.")
    ],
    aspect_ratio: AspectRatioArg = "1:1",
    thinking_level: ThinkingArg = DEFAULT_THINKING_LEVEL,
    background: BackgroundArg = "auto",
) -> ImageToolResult:
    """Edit an image file on disk with a text prompt (a transparent PNG keeps its alpha)."""
    return await _interact(
        "edit_local",
        "Local image edit failed",
        {"type": "text", "text": edit_prompt},
        thinking_level,
        aspect_ratio,
        image_paths=(image_path,),
        background=background,
    )


@mcp.tool(title="Restyle local image", annotations=IMAGE_TOOL)
async def edit_local_image_with_style(
    image_path: Annotated[
        str, Field(description="The image whose subject and composition to keep.")
    ],
    style_image_path: Annotated[
        str, Field(description="The image whose visual style to borrow.")
    ],
    edit_prompt: Annotated[
        str, Field(description="Extra direction; may be short.")
    ] = "",
    aspect_ratio: AspectRatioArg = "1:1",
    thinking_level: ThinkingArg = DEFAULT_THINKING_LEVEL,
    background: BackgroundArg = "auto",
) -> ImageToolResult:
    """Redraw one image file in the style of another image file."""
    # The style image goes first, then the target image, then the prompt.
    prompt = (
        "Apply the exact visual style, artistic technique, color palette, and lighting "
        "from the first image to the second image, keeping the second image's subject "
        f"and composition. {edit_prompt}"
    ).strip()
    return await _interact(
        "style_edit",
        "Style edit failed",
        {"type": "text", "text": prompt},
        thinking_level,
        aspect_ratio,
        image_paths=(style_image_path, image_path),
        background=background,
    )


@mcp.tool(title="Upscale image", annotations=IMAGE_TOOL)
async def upscale_image(
    previous_interaction_id: Annotated[
        str | None,
        Field(description="Upscale the image from this earlier interaction."),
    ] = None,
    image_path: Annotated[
        str | None, Field(description="Or upscale this image file on disk.")
    ] = None,
    image_size: Annotated[
        UpscaleSize,
        Field(
            description="Target size. 8K needs a 2K-or-larger input: upscale a 1K "
            "image to 2K first."
        ),
    ] = "2K",
) -> ImageToolResult:
    """Enlarge one image to 2K, 4K or 8K, keeping its composition and aspect ratio."""
    try:
        if (previous_interaction_id is None) == (image_path is None):
            raise ValueError(
                "Give exactly one of previous_interaction_id or image_path."
            )
        if image_size not in SUPPORTED_UPSCALE_SIZES:
            raise ValueError(
                f"Unsupported upscale size '{image_size}'. "
                f"Supported sizes: {', '.join(sorted(SUPPORTED_UPSCALE_SIZES))}"
            )
        # Direct upsampling takes images only: text in the input, an aspect ratio
        # or a thinking level is a 400 or ignored, so none is sent.
        kwargs: dict[str, Any] = {}
        if previous_interaction_id:
            kwargs["previous_interaction_id"] = previous_interaction_id
            input_: Any = []
        else:
            input_ = [_get_image_data(cast(str, image_path))]
        interaction = await _get_client().aio.interactions.create(
            model=MODEL_NAME,
            input=input_,
            response_format=cast(Any, {"type": "image", "image_size": image_size}),
            generation_config=cast(Any, {"image_config": {"task": "upscale"}}),
            store=True,
            **kwargs,
        )
        return _handle_response(interaction, "upscale", "n/a", image_size=image_size)
    except Exception as e:
        logger.exception("Upscale failed")
        return _error(f"Upscale failed: {e!s}")


@mcp.tool(title="NB3 help", annotations=HELP_TOOL)
def get_help() -> str:
    """Summarize the server configuration and the available image tools."""
    key_status = "Set" if _api_key() else "Not Set"
    output_dir = os.path.abspath(os.environ.get("IMAGE_OUTPUT_DIR", "."))
    ratios = ", ".join(f"`{r}`" for r in get_args(AspectRatio))
    levels = ", ".join(f"`{t}`" for t in get_args(ThinkingLevel))

    return (
        f"### 🌌 NB3 Agent v{__version__} ({MODEL_NAME}) Help & Configuration\n\n"
        "Generates and edits images with **Nano Banana 3** through Gemini's stateful "
        f"**Interactions API**, at its cheapest settings: every image is `{IMAGE_SIZE}` and "
        f"thinking defaults to `{DEFAULT_THINKING_LEVEL}`.\n\n"
        "#### ⚙️ Configuration (environment variables)\n"
        "- **`NB3_GEMINI_API_KEY` / `GEMINI_API_KEY` / `GOOGLE_API_KEY`**: Gemini API key, "
        "checked in that order (the first is set by the Claude Code plugin's config).\n"
        f"  - *Current Status:* `{key_status}`\n"
        "- **`GEMINI_MODEL_NAME`**: interactions model to use.\n"
        f"  - *Current Value:* `{MODEL_NAME}`\n"
        "- **`IMAGE_OUTPUT_DIR`**: where generated and edited images are saved.\n"
        f"  - *Current Value:* `{output_dir}`\n\n"
        "#### 🧰 Tools\n"
        "- **`generate_image`**(`prompt`, `aspect_ratio`, `thinking_level`, `background`): "
        "new image from text.\n"
        "- **`edit_image`**(`previous_interaction_id`, `edit_prompt`, `thinking_level`, "
        "`background`): edit an image this server made, keeping continuity.\n"
        "- **`edit_local_image`**(`image_path`, `edit_prompt`, `aspect_ratio`, `thinking_level`, "
        "`background`): edit an image file on disk.\n"
        "- **`edit_local_image_with_style`**(`image_path`, `style_image_path`, `edit_prompt`, "
        "`aspect_ratio`, `thinking_level`, `background`): redraw an image in another image's style.\n"
        "- **`upscale_image`**(`previous_interaction_id` or `image_path`, `image_size`): "
        "enlarge to `2K`, `4K` or `8K` (8K needs a 2K input).\n"
        "- **`get_help`**: this text.\n\n"
        f"`aspect_ratio`: {ratios} (default `1:1`). `thinking_level`: {levels} "
        f"(default `{DEFAULT_THINKING_LEVEL}`). `background`: `auto`, `opaque`, "
        "`transparent` (default `auto`; `transparent` returns an RGBA PNG).\n\n"
        "#### 💾 Results\n"
        "Each image tool returns the 🟢/🔴 status text, the image itself, and structured "
        "content (`interaction_id`, `saved_to`, `mime_type`, `model`, `image_size`, "
        "`thinking_level`, `background`). Failures set `isError`. Files are saved as "
        "`<prefix>_<timestamp>_<hex>.<ext>`. Calls use `store=True`, so pass the "
        "`interaction_id` to `edit_image` for multi-turn edits."
    )


if __name__ == "__main__":
    mcp.run()
