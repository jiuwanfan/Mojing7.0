import base64
import unittest

from runtime.image_utils import decode_image_response, gpt_image_size_from_resolution, image_size_from_resolution


class ImageUtilsTests(unittest.TestCase):
    def test_decode_image_response_from_b64_json(self):
        raw = b"png-bytes"
        encoded = base64.b64encode(raw).decode("ascii")

        self.assertEqual(decode_image_response({"data": [{"b64_json": encoded}]}), raw)

    def test_image_size_from_resolution_and_ratio(self):
        width, height, size = image_size_from_resolution("2K", "16:9")

        self.assertEqual(width, 2048)
        self.assertEqual(height, 1152)
        self.assertEqual(size, "2048x1152")

    def test_gpt_image_size_supports_auto_chinese_label(self):
        self.assertEqual(gpt_image_size_from_resolution("自动"), "1024x1024")


if __name__ == "__main__":
    unittest.main()
