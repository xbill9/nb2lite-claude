import asyncio
import os
import tempfile
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from mcp.types import CallToolResult, TextContent

import server
from server import (
    _get_image_data,
    edit_image,
    edit_local_image,
    edit_local_image_with_style,
    generate_image,
    get_help,
    mcp,
    upscale_image,
)

PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00"
    b"\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\nIDATx\x9cc\x00\x01\x00\x00\x05\x00\x01\r\n"
    b"-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
)


def run(coro):
    return asyncio.run(coro)


def text_of(result: CallToolResult) -> str:
    block = result.content[0]
    assert isinstance(block, TextContent)
    return block.text


def mock_client(interaction=None, side_effect=None) -> MagicMock:
    """A genai client whose async interactions.create returns `interaction`."""
    client = MagicMock()
    client.aio.interactions.create = AsyncMock(
        return_value=interaction, side_effect=side_effect
    )
    return client


def image_interaction(id_="int_123", mime="image/png", data=b"dummy_png_bytes"):
    interaction = MagicMock()
    interaction.id = id_
    interaction.output_image.mime_type = mime
    interaction.output_image.data = data
    return interaction


class TestNB3Agent(unittest.TestCase):
    def setUp(self):
        self.test_dir = tempfile.TemporaryDirectory()
        self.test_image_path = os.path.join(self.test_dir.name, "test.png")
        with open(self.test_image_path, "wb") as f:
            f.write(PNG)
        self.env = patch.dict(os.environ, {"IMAGE_OUTPUT_DIR": self.test_dir.name})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.test_dir.cleanup()

    def test_get_image_data_valid(self):
        data = _get_image_data(self.test_image_path)
        self.assertEqual(data["type"], "image")
        self.assertEqual(data["mime_type"], "image/png")
        self.assertTrue(len(data["data"]) > 0)

    def test_get_image_data_missing(self):
        with self.assertRaises(FileNotFoundError):
            _get_image_data("non_existent_file.png")

    @patch("server._get_client")
    def test_generate_image_success(self, get_client):
        """Success returns status text, the image itself and structured content."""
        get_client.return_value = mock_client(image_interaction())
        result = run(generate_image(prompt="test prompt"))

        self.assertFalse(result.is_error)
        self.assertIn("🟢 Image successfully saved!", text_of(result))
        self.assertEqual(result.content[1].type, "image")
        self.assertEqual(result.content[1].mime_type, "image/png")
        sc = result.structured_content
        self.assertEqual(sc["interaction_id"], "int_123")
        self.assertTrue(os.path.isfile(sc["saved_to"]))
        with open(sc["saved_to"], "rb") as f:
            self.assertEqual(f.read(), b"dummy_png_bytes")

    @patch("server._get_client")
    def test_generate_image_no_output_image(self, get_client):
        interaction = MagicMock(id="int_123", output_image=None)
        get_client.return_value = mock_client(interaction)
        result = run(generate_image(prompt="test prompt"))

        self.assertIn("🟢 Interaction completed successfully.", text_of(result))
        self.assertIn("No direct image output was found", text_of(result))
        self.assertIsNone(result.structured_content["saved_to"])
        self.assertEqual(len(result.content), 1)

    @patch("server._get_client")
    def test_generate_image_failure(self, get_client):
        """API errors come back as isError results, not exceptions."""
        get_client.return_value = mock_client(side_effect=Exception("API Key expired"))
        result = run(generate_image(prompt="test prompt"))
        self.assertTrue(result.is_error)
        self.assertIn("🔴 Image generation failed: API Key expired", text_of(result))

    @patch("server._get_client")
    def test_edit_image_success(self, get_client):
        """Base64 string image data is decoded; previous_interaction_id is passed."""
        client = mock_client(
            image_interaction("int_456", "image/jpeg", "ZHVtbXlfanBlZw==")
        )
        get_client.return_value = client
        result = run(
            edit_image(previous_interaction_id="int_123", edit_prompt="add stars")
        )

        self.assertIn("int_456", text_of(result))
        self.assertTrue(result.structured_content["saved_to"].endswith(".jpg"))
        kwargs = client.aio.interactions.create.call_args.kwargs
        self.assertEqual(kwargs["previous_interaction_id"], "int_123")

    @patch("server._get_client")
    def test_style_edit_input_order(self, get_client):
        """Style image first, then the target image, then the prompt."""
        style_path = os.path.join(self.test_dir.name, "style.webp")
        with open(style_path, "wb") as f:
            f.write(b"webp")
        client = mock_client(image_interaction())
        get_client.return_value = client
        run(
            edit_local_image_with_style(
                image_path=self.test_image_path, style_image_path=style_path
            )
        )
        parts = client.aio.interactions.create.call_args.kwargs["input"]
        self.assertEqual(parts[0]["mime_type"], "image/webp")
        self.assertEqual(parts[1]["mime_type"], "image/png")
        self.assertEqual(parts[2]["type"], "text")

    def test_handle_response_steps_schema(self):
        """A real steps-schema Interaction exposes output_image (requires google-genai>=2)."""
        from google.genai.interactions import Interaction

        interaction = Interaction.model_validate(
            {
                "id": "int_steps",
                "status": "completed",
                "steps": [
                    {
                        "type": "model_output",
                        "content": [
                            {
                                "type": "image",
                                "data": "aGVsbG8=",
                                "mime_type": "image/png",
                            }
                        ],
                    }
                ],
            }
        )
        result = server._handle_response(interaction, "steps", "minimal")
        self.assertIn("🟢 Image successfully saved!", text_of(result))
        self.assertEqual(result.structured_content["interaction_id"], "int_steps")

    @patch("server.genai.Client")
    def test_api_key_precedence(self, client_cls):
        """Plugin-configured key wins; an empty plugin key falls back to GEMINI_API_KEY."""
        env = {"NB3_GEMINI_API_KEY": "plugin-key", "GEMINI_API_KEY": "env-key"}
        with patch.dict(os.environ, env), patch.object(server, "client", None):
            server._get_client()
        self.assertEqual(client_cls.call_args.kwargs["api_key"], "plugin-key")
        self.assertEqual(
            client_cls.call_args.kwargs["http_options"]["api_version"], "v1beta"
        )

        env["NB3_GEMINI_API_KEY"] = ""
        with patch.dict(os.environ, env), patch.object(server, "client", None):
            server._get_client()
        self.assertEqual(client_cls.call_args.kwargs["api_key"], "env-key")

    def test_tool_schemas(self):
        """Tools advertise enums, annotations and an output schema."""
        tools = {t.name: t for t in run(mcp.list_tools())}
        self.assertEqual(
            set(tools),
            {
                "generate_image",
                "edit_image",
                "edit_local_image",
                "edit_local_image_with_style",
                "upscale_image",
                "get_help",
            },
        )
        gen = tools["generate_image"]
        props = gen.input_schema["properties"]
        self.assertEqual(
            set(props["thinking_level"]["enum"]), {"minimal", "medium", "high"}
        )
        self.assertEqual(props["thinking_level"]["default"], "minimal")
        self.assertIn("16:9", props["aspect_ratio"]["enum"])
        self.assertEqual(
            set(props["background"]["enum"]), {"auto", "opaque", "transparent"}
        )
        self.assertEqual(props["background"]["default"], "auto")
        up = tools["upscale_image"].input_schema["properties"]
        self.assertEqual(set(up["image_size"]["enum"]), {"2K", "4K", "8K"})
        self.assertEqual(up["image_size"]["default"], "2K")
        self.assertIn("interaction_id", gen.output_schema["properties"])
        self.assertTrue(gen.annotations.open_world_hint)
        self.assertFalse(gen.annotations.destructive_hint)
        self.assertTrue(tools["get_help"].annotations.read_only_hint)

    def test_schema_rejects_low_thinking(self):
        """Over MCP, 'low' is rejected by the schema before any API call."""
        from mcp.server.mcpserver.exceptions import ToolError

        with patch("server._get_client") as get_client:
            with self.assertRaisesRegex(ToolError, "thinking_level"):
                run(
                    mcp.call_tool(
                        "generate_image", {"prompt": "x", "thinking_level": "low"}
                    )
                )
            get_client.assert_not_called()

    def test_get_help(self):
        result = get_help()
        for name in (
            "generate_image",
            "edit_image",
            "edit_local_image_with_style",
            "get_help",
            "GEMINI_MODEL_NAME",
        ):
            self.assertIn(name, result)

    def test_validation_invalid_aspect_ratio(self):
        result = run(generate_image(prompt="test", aspect_ratio="21:9"))
        self.assertTrue(result.is_error)
        self.assertIn("Unsupported aspect ratio '21:9'", text_of(result))

    def test_validation_invalid_thinking_level(self):
        result = run(generate_image(prompt="test", thinking_level="ultra"))
        self.assertIn("Unsupported thinking level 'ultra'", text_of(result))

    def test_validation_low_thinking_rejected(self):
        """Nano Banana 3 has no 'low' thinking level."""
        result = run(generate_image(prompt="test", thinking_level="low"))
        self.assertIn("Unsupported thinking level 'low'", text_of(result))

    @patch("server._get_client")
    def test_cheapest_defaults_sent(self, get_client):
        """Every tool's default call uses Nano Banana 3 at 1K with minimal thinking."""
        client = mock_client(MagicMock(id="int_1", output_image=None))
        get_client.return_value = client

        async def all_tools():
            await generate_image(prompt="test")
            await edit_image(previous_interaction_id="int_1", edit_prompt="x")
            await edit_local_image(image_path=self.test_image_path, edit_prompt="x")
            await edit_local_image_with_style(
                image_path=self.test_image_path,
                style_image_path=self.test_image_path,
                edit_prompt="x",
            )

        run(all_tools())
        calls = client.aio.interactions.create.call_args_list
        self.assertEqual(len(calls), 4)
        for call in calls:
            kwargs = call.kwargs
            self.assertEqual(kwargs["model"], "gemini-nano-banana-3")
            self.assertEqual(kwargs["response_format"]["image_size"], "1K")
            # "auto" is the API default and is left out of the request
            self.assertNotIn("background", kwargs["response_format"])
            self.assertEqual(kwargs["generation_config"]["thinking_level"], "minimal")
            self.assertTrue(kwargs["store"])

    @patch("server._get_client")
    def test_transparent_background_sent(self, get_client):
        """background='transparent' reaches response_format and the result."""
        client = mock_client(image_interaction())
        get_client.return_value = client
        result = run(generate_image(prompt="a logo", background="transparent"))
        kwargs = client.aio.interactions.create.call_args.kwargs
        self.assertEqual(kwargs["response_format"]["background"], "transparent")
        self.assertEqual(result.structured_content["background"], "transparent")
        self.assertTrue(result.structured_content["saved_to"].endswith(".png"))

    def test_validation_invalid_background(self):
        result = run(generate_image(prompt="test", background="checkerboard"))
        self.assertTrue(result.is_error)
        self.assertIn("Unsupported background 'checkerboard'", text_of(result))

    @patch("server._get_client")
    def test_upscale_by_interaction(self, get_client):
        """Upscale sends no text, no aspect ratio and the upscale task."""
        client = mock_client(image_interaction("int_up", "image/jpeg", b"big"))
        get_client.return_value = client
        result = run(upscale_image(previous_interaction_id="int_1", image_size="4K"))
        kwargs = client.aio.interactions.create.call_args.kwargs
        self.assertEqual(kwargs["input"], [])
        self.assertEqual(kwargs["previous_interaction_id"], "int_1")
        self.assertEqual(
            kwargs["response_format"], {"type": "image", "image_size": "4K"}
        )
        self.assertEqual(
            kwargs["generation_config"], {"image_config": {"task": "upscale"}}
        )
        self.assertEqual(result.structured_content["image_size"], "4K")

    @patch("server._get_client")
    def test_upscale_local_file(self, get_client):
        client = mock_client(image_interaction())
        get_client.return_value = client
        run(upscale_image(image_path=self.test_image_path))
        kwargs = client.aio.interactions.create.call_args.kwargs
        self.assertEqual(len(kwargs["input"]), 1)
        self.assertEqual(kwargs["input"][0]["type"], "image")
        self.assertNotIn("previous_interaction_id", kwargs)
        self.assertEqual(kwargs["response_format"]["image_size"], "2K")

    def test_upscale_needs_exactly_one_source(self):
        for args in ({}, {"previous_interaction_id": "x", "image_path": "y"}):
            result = run(upscale_image(**args))
            self.assertTrue(result.is_error)
            self.assertIn("exactly one", text_of(result))


if __name__ == "__main__":
    unittest.main()
