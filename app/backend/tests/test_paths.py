import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from runtime import paths


class RuntimePathTests(unittest.TestCase):
    def test_persisted_data_dir_is_used_without_environment_override(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            pointer = root / ".mojing-data-location.json"
            target = root / "custom-data"
            with patch.object(paths, "DATA_LOCATION_FILE", pointer), patch.dict(os.environ, {"MOJING_DATA_DIR": ""}):
                paths.persist_data_dir(target)
                self.assertEqual(paths.resolve_data_dir(), target.resolve())
                self.assertIn('"dataDir"', pointer.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
