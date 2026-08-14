import asyncio
import base64
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from plugins.gpt_image.plugin import Node
from runtime.base import RuntimeContext


IMAGE_RESPONSE = {"data": [{"b64_json": base64.b64encode(b"fake-image").decode("ascii")}]}


class GptImagePluginTests(unittest.TestCase):
    def test_reference_image_uses_multipart_edit_endpoint(self):
        async def run():
            with tempfile.TemporaryDirectory() as temp_dir:
                root = Path(temp_dir)
                reference = root / "reference.png"
                reference.write_bytes(b"reference-image")
                context = RuntimeContext(
                    job_id="job_test",
                    node_id="gpt_1",
                    variables={},
                    inputs={"image1": {"path": str(reference), "mime": "image/png"}},
                    params={"prompt": "make it cinematic", "model": "gpt-image-2", "size": "1024x1024"},
                    output_dir=root,
                )
                with patch("runtime.image_utils.INPUTS_DIR", root), patch(
                    "plugins.gpt_image.plugin.post_multipart", return_value=IMAGE_RESPONSE
                ) as post_multipart, patch(
                    "plugins.gpt_image.plugin.post_json"
                ) as post_json:
                    result = await Node().run(context)

            post_json.assert_not_called()
            post_multipart.assert_called_once()
            endpoint, fields, files = post_multipart.call_args.args
            self.assertEqual(endpoint, "/images/edits")
            self.assertEqual(fields["model"], "gpt-image-2")
            self.assertIn("strong visual references", fields["prompt"])
            self.assertEqual(files[0]["field_name"], "image")
            self.assertEqual(files[0]["filename"], "reference.png")
            self.assertEqual(result["image"]["reference_images_count"], 1)
            self.assertEqual(result["image"]["api_mode"], "edit")

        asyncio.run(run())

    def test_without_reference_image_keeps_generation_endpoint(self):
        async def run():
            with tempfile.TemporaryDirectory() as temp_dir:
                context = RuntimeContext(
                    job_id="job_test",
                    node_id="gpt_1",
                    variables={},
                    inputs={},
                    params={"prompt": "make an icon", "model": "gpt-image-2", "size": "1024x1024"},
                    output_dir=Path(temp_dir),
                )
                with patch("plugins.gpt_image.plugin.post_json", return_value=IMAGE_RESPONSE) as post_json, patch(
                    "plugins.gpt_image.plugin.post_multipart"
                ) as post_multipart:
                    result = await Node().run(context)

            post_multipart.assert_not_called()
            post_json.assert_called_once()
            self.assertEqual(post_json.call_args.args[0], "/images/generations")
            self.assertEqual(result["image"]["reference_images_count"], 0)
            self.assertEqual(result["image"]["api_mode"], "generate")

        asyncio.run(run())


if __name__ == "__main__":
    unittest.main()
