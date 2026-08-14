import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from plugins.agnes_video.plugin import CREATE_ENDPOINT, DEFAULT_MODEL, RESULT_ENDPOINT, Node
from runtime.base import RuntimeContext


CREATE_RESPONSE = {
    "id": "task_test",
    "task_id": "task_test",
    "video_id": "video_test",
    "status": "queued",
    "progress": 0,
}

RESULT_RESPONSE = {
    "id": "task_test",
    "task_id": "task_test",
    "video_id": "video_test",
    "status": "completed",
    "progress": 100,
    "url": "https://example.com/video.mp4",
    "seconds": "5.0",
    "size": "1152x768",
}


class AgnesVideoPluginTests(unittest.TestCase):
    def test_text_to_video_creates_task_polls_and_saves_mp4(self):
        async def run():
            with tempfile.TemporaryDirectory() as temp_dir:
                context = RuntimeContext(
                    job_id="job_test",
                    node_id="agnes_video_1",
                    variables={},
                    inputs={"user_prompt": "a product reveal shot"},
                    params={
                        "model": DEFAULT_MODEL,
                        "width": 1152,
                        "height": 768,
                        "num_frames": "121",
                        "frame_rate": "24",
                        "poll_timeout": 30,
                    },
                    output_dir=Path(temp_dir),
                )
                with patch("plugins.agnes_video.plugin._env", return_value="sk-test-key"), patch(
                    "plugins.agnes_video.plugin._post_video", return_value=CREATE_RESPONSE
                ) as post_video, patch(
                    "plugins.agnes_video.plugin._wait_for_video", return_value=RESULT_RESPONSE
                ) as wait_for_video, patch(
                    "plugins.agnes_video.plugin._download_video", return_value=b"fake-video"
                ) as download_video:
                    result = await Node().run(context)
                    self.assertTrue(Path(result["video"]["path"]).exists())
                    self.assertEqual(Path(result["video"]["path"]).read_bytes(), b"fake-video")

            post_video.assert_called_once()
            payload, api_key = post_video.call_args.args
            self.assertEqual(api_key, "sk-test-key")
            self.assertEqual(payload["model"], DEFAULT_MODEL)
            self.assertEqual(payload["prompt"], "a product reveal shot")
            self.assertEqual(payload["width"], 1152)
            self.assertEqual(payload["height"], 768)
            self.assertEqual(payload["num_frames"], 121)
            self.assertEqual(payload["frame_rate"], 24.0)
            self.assertNotIn("image", payload)
            wait_for_video.assert_called_once()
            download_video.assert_called_once_with("https://example.com/video.mp4")
            self.assertEqual(result["video"]["mime"], "video/mp4")
            self.assertEqual(result["video"]["video_id"], "video_test")

        asyncio.run(run())

    def test_image_to_video_uses_public_image_url(self):
        async def run():
            with tempfile.TemporaryDirectory() as temp_dir:
                context = RuntimeContext(
                    job_id="job_test",
                    node_id="agnes_video_1",
                    variables={},
                    inputs={"user_prompt": "animate it", "image_url": "https://example.com/input.png"},
                    params={"model": DEFAULT_MODEL, "mode": "image_to_video"},
                    output_dir=Path(temp_dir),
                )
                with patch("plugins.agnes_video.plugin._env", return_value="sk-test-key"), patch(
                    "plugins.agnes_video.plugin._post_video", return_value=CREATE_RESPONSE
                ) as post_video, patch(
                    "plugins.agnes_video.plugin._wait_for_video", return_value=RESULT_RESPONSE
                ), patch(
                    "plugins.agnes_video.plugin._download_video", return_value=b"fake-video"
                ):
                    await Node().run(context)

            payload, _api_key = post_video.call_args.args
            self.assertEqual(payload["image"], "https://example.com/input.png")
            self.assertEqual(payload["mode"], "ti2vid")

        asyncio.run(run())

    def test_missing_api_key_has_clear_error(self):
        async def run():
            with tempfile.TemporaryDirectory() as temp_dir:
                context = RuntimeContext(
                    job_id="job_test",
                    node_id="agnes_video_1",
                    variables={},
                    inputs={"user_prompt": "make a video"},
                    params={"model": DEFAULT_MODEL},
                    output_dir=Path(temp_dir),
                )
                with patch("plugins.agnes_video.plugin._env", return_value=""):
                    with self.assertRaisesRegex(RuntimeError, "Missing AGNES_AI_API_KEY"):
                        await Node().run(context)

        asyncio.run(run())

    def test_endpoint_constants_match_documentation(self):
        self.assertEqual(CREATE_ENDPOINT, "/v1/videos")
        self.assertEqual(RESULT_ENDPOINT, "/agnesapi")


if __name__ == "__main__":
    unittest.main()
