import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from runtime.upgrade import prepare_data_upgrade


class UpgradeTests(unittest.TestCase):
    def test_existing_workflow_and_canvas_are_backed_up_before_schema_change(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            workflows = root / "workflows"
            canvases = root / "canvases"
            config = root / "config"
            db = root / "db"
            workflows.mkdir()
            canvases.mkdir()
            config.mkdir()
            db.mkdir()
            (workflows / "workspace.json").write_text('{"revision": 7}', encoding="utf-8")
            (canvases / "canvas.json").write_text('{"snapshot": {}}', encoding="utf-8")
            with patch("runtime.upgrade.DATA_DIR", root), patch("runtime.upgrade.WORKFLOWS_DIR", workflows), patch(
                "runtime.upgrade.CANVASES_DIR", canvases
            ), patch("runtime.upgrade.CONFIG_DIR", config), patch("runtime.upgrade.DB_DIR", db):
                backup = prepare_data_upgrade("5.0.0")

            self.assertIsNotNone(backup)
            self.assertTrue((backup / "workflows" / "workspace.json").exists())
            self.assertTrue((backup / "canvases" / "canvas.json").exists())
            manifest = json.loads((config / "data-schema.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["schemaVersion"], 2)

    def test_current_schema_does_not_create_repeated_backup(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            config = root / "config"
            config.mkdir()
            (config / "data-schema.json").write_text('{"schemaVersion": 2}', encoding="utf-8")
            with patch("runtime.upgrade.CONFIG_DIR", config):
                self.assertIsNone(prepare_data_upgrade("5.0.0"))
