import json
import unittest

from runtime.plugins import PluginRegistry


class PluginRegistryTests(unittest.TestCase):
    def test_registry_rejects_invalid_port_type(self):
        with self.subTest("invalid output type"):
            import tempfile
            from pathlib import Path

            with tempfile.TemporaryDirectory() as temp_dir:
                root = Path(temp_dir)
                plugin = root / "bad"
                plugin.mkdir()
                (plugin / "schema.json").write_text(
                    json.dumps(
                        {
                            "id": "bad",
                            "name": "Bad",
                            "category": "Input",
                            "inputs": [],
                            "outputs": [{"name": "value", "type": "unknown"}],
                            "fields": [],
                        }
                    ),
                    encoding="utf-8",
                )
                (plugin / "plugin.py").write_text("class Node: pass\n", encoding="utf-8")

                with self.assertRaisesRegex(ValueError, "unsupported type"):
                    PluginRegistry(root).load()


if __name__ == "__main__":
    unittest.main()
