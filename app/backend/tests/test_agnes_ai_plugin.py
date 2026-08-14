import asyncio
import base64
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from plugins.agnes_ai.plugin import DEFAULT_MODEL, ENDPOINT, Node
from runtime.base import RuntimeContext


IMAGE_RESPONSE = {"data": [{"b64_json": base64.b64encode(b"fake-image").decode("ascii")}]}


class AgnesAiPluginTests(unittest.TestCase):
    def test_text_to_image_uses_return_base64(self):
        async def run():
            with tempfile.TemporaryDirectory() as temp_dir:
                context = RuntimeContext(
                    job_id="job_test",
                    node_id="agnes_1",
                    variables={},
                    inputs={"user_prompt": "make a glass icon"},
                    params={"model": DEFAULT_MODEL, "resolution": "1K", "aspect_ratio": "1:1"},
                    output_dir=Path(temp_dir),
                )
                with patch("plugins.agnes_ai.plugin._env", return_value="sk-test-key"), patch(
                    "plugins.agnes_ai.plugin._post_agnes_json", return_value=IMAGE_RESPONSE
                ) as post_json:
                    result = await Node().run(context)
                    self.assertTrue(Path(result["image"]["path"]).exists())

            post_json.assert_called_once()
            payload, api_key = post_json.call_args.args
            self.assertEqual(api_key, "sk-test-key")
            self.assertEqual(payload["model"], DEFAULT_MODEL)
            self.assertEqual(payload["prompt"], "make a glass icon")
            self.assertEqual(payload["size"], "1024x1024")
            self.assertTrue(payload["return_base64"])
            self.assertNotIn("response_format", payload)
            self.assertNotIn("tags", payload)
            self.assertEqual(result["image"]["api_mode"], "generate")
            self.assertEqual(result["image"]["reference_images_count"], 0)

        asyncio.run(run())

    def test_image_to_image_uses_image_array_and_extra_body(self):
        async def run():
            with tempfile.TemporaryDirectory() as temp_dir:
                root = Path(temp_dir)
                reference = root / "reference.png"
                reference.write_bytes(b"reference-image")
                context = RuntimeContext(
                    job_id="job_test",
                    node_id="agnes_1",
                    variables={},
                    inputs={
                        "user_prompt": "turn it into an icon",
                        "image1": {"path": str(reference), "mime": "image/png"},
                        "image1_inprompt": "keep the silhouette",
                    },
                    params={"model": DEFAULT_MODEL, "resolution": "1K", "aspect_ratio": "16:9"},
                    output_dir=root,
                )
                with patch("runtime.image_utils.INPUTS_DIR", root), patch(
                    "plugins.agnes_ai.plugin._env", return_value="sk-test-key"
                ), patch(
                    "plugins.agnes_ai.plugin._post_agnes_json", return_value=IMAGE_RESPONSE
                ) as post_json:
                    result = await Node().run(context)

            payload, _api_key = post_json.call_args.args
            self.assertEqual(payload["size"], "1024x576")
            self.assertIsInstance(payload["image"], list)
            self.assertTrue(payload["image"][0].startswith("data:image/png;base64,"))
            self.assertEqual(payload["extra_body"], {"response_format": "b64_json"})
            self.assertNotIn("return_base64", payload)
            self.assertNotIn("response_format", payload)
            self.assertNotIn("tags", payload)
            self.assertIn("Reference note: keep the silhouette", payload["prompt"])
            self.assertEqual(result["image"]["api_mode"], "edit")
            self.assertEqual(result["image"]["reference_images_count"], 1)

        asyncio.run(run())

    def test_missing_api_key_has_clear_error(self):
        async def run():
            with tempfile.TemporaryDirectory() as temp_dir:
                context = RuntimeContext(
                    job_id="job_test",
                    node_id="agnes_1",
                    variables={},
                    inputs={"user_prompt": "make an icon"},
                    params={"model": DEFAULT_MODEL},
                    output_dir=Path(temp_dir),
                )
                with patch("plugins.agnes_ai.plugin._env", return_value=""):
                    with self.assertRaisesRegex(RuntimeError, "Missing AGNES_AI_API_KEY"):
                        await Node().run(context)

        asyncio.run(run())

    def test_endpoint_constant_matches_documentation(self):
        self.assertEqual(ENDPOINT, "/v1/images/generations")


if __name__ == "__main__":
    unittest.main()
