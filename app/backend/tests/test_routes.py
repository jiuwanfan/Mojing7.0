import asyncio
import json
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi import HTTPException

from api.routes import (
    DESKTOP_HELPER_METADATA_FILE,
    _canvas_dir,
    _canvas_file,
    _canvas_location,
    _canvas_summary,
    _copy_runtime_data,
    _months_to_days,
    _is_recent_timestamp,
    _normalize_workflow_workspace,
    _read_desktop_helper_metadata,
    _read_canvas,
    _read_workflow_workspace,
    _validate_storage_target,
    _output_path_from_metadata,
    purge_canvas,
    _write_json_atomic,
    router,
)


class RouteHelperTests(unittest.TestCase):
    def test_infinite_canvas_has_no_ai_generation_routes(self):
        canvas_routes = {route.path for route in router.routes if route.path.startswith("/api/canvases")}

        self.assertNotIn("/api/canvases/{canvas_id}/ai-edit", canvas_routes)
        self.assertNotIn("/api/canvases/{canvas_id}/ai-generate", canvas_routes)

    def test_canvas_library_routes_are_available(self):
        canvas_routes = {(route.path, next(iter(route.methods or []), "")) for route in router.routes if route.path.startswith("/api/canvases")}

        self.assertTrue(any(path == "/api/canvases/{canvas_id}/duplicate" for path, _method in canvas_routes))
        self.assertTrue(any(path == "/api/canvases/{canvas_id}/preview" for path, _method in canvas_routes))

    def test_months_to_days_clamps_to_supported_gallery_range(self):
        self.assertEqual(_months_to_days(1), 31)
        self.assertEqual(_months_to_days(6), 186)
        self.assertEqual(_months_to_days(99), 744)
        self.assertEqual(_months_to_days(0), 31)

    def test_gallery_recent_timestamp_uses_requested_window(self):
        recent = datetime.now(timezone.utc) - timedelta(days=30)
        old = datetime.now(timezone.utc) - timedelta(days=220)

        self.assertTrue(_is_recent_timestamp(recent.isoformat(), 186))
        self.assertFalse(_is_recent_timestamp(old.isoformat(), 186))
        self.assertFalse(_is_recent_timestamp(None, 186))

    def test_workflow_workspace_normalization_keeps_existing_tree(self):
        workspace = _normalize_workflow_workspace(
            {
                "activeWorkflowId": "",
                "collapsed": True,
                "favoriteIds": ["a", "", 12],
                "rootWorkflows": [{"id": "a", "name": "A", "document": {"nodes": [], "edges": [], "variables": {}}}],
                "groups": [{"id": "g", "name": "G", "collapsed": False, "workflows": []}],
            }
        )

        self.assertEqual(workspace["activeWorkflowId"], "a")
        self.assertTrue(workspace["collapsed"])
        self.assertEqual(workspace["favoriteIds"], ["a", "12"])
        self.assertEqual(len(workspace["rootWorkflows"]), 1)
        self.assertEqual(len(workspace["groups"]), 1)

    def test_canvas_document_round_trip_and_summary(self):
        with TemporaryDirectory() as folder, patch("api.routes.CANVASES_DIR", Path(folder)):
            canvas_id = "canvas-test-01"
            document = {
                "id": canvas_id,
                "title": "测试画布",
                "createdAt": "2026-01-01T00:00:00+00:00",
                "updatedAt": "2026-01-02T00:00:00+00:00",
                "snapshot": {"store": {}},
                "metadata": {
                    "shapeCount": 4,
                    "imageCount": 3,
                    "previewRevision": 7,
                    "favorite": True,
                    "galleryHidden": True,
                    "deleted": False,
                },
            }
            _write_json_atomic(_canvas_file(canvas_id), document)
            loaded = _read_canvas(canvas_id)

            self.assertEqual(loaded["title"], "测试画布")
            summary = _canvas_summary(loaded)
            self.assertEqual(summary["shapeCount"], 4)
            self.assertEqual(summary["imageCount"], 3)
            self.assertEqual(summary["previewRevision"], 7)
            self.assertTrue(summary["favorite"])
            self.assertTrue(summary["galleryHidden"])
            self.assertFalse(summary["deleted"])

    def test_canvas_recovers_from_valid_backup_when_primary_is_corrupted(self):
        with TemporaryDirectory() as folder, patch("api.routes.CANVASES_DIR", Path(folder)):
            canvas_id = "canvas-recovery-01"
            path = _canvas_file(canvas_id)
            _write_json_atomic(path, {"id": canvas_id, "title": "版本一"}, backup_count=3)
            _write_json_atomic(path, {"id": canvas_id, "title": "版本二"}, backup_count=3)
            path.write_text("{broken", encoding="utf-8")

            loaded = _read_canvas(canvas_id)

            self.assertEqual(loaded["title"], "版本一")
            self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["title"], "版本一")

    def test_canvas_accepts_legacy_utf8_bom_document(self):
        with TemporaryDirectory() as folder, patch("api.routes.CANVASES_DIR", Path(folder)):
            canvas_id = "canvas-bom-01"
            path = _canvas_file(canvas_id)
            path.parent.mkdir(parents=True)
            path.write_text('{"id":"canvas-bom-01","snapshot":{"store":{}}}', encoding="utf-8-sig")
            loaded = _read_canvas(canvas_id)
            self.assertEqual(loaded["id"], canvas_id)

    def test_workflow_workspace_recovers_from_backup(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "workspace.json"
            first = {
                "version": 2,
                "revision": 1,
                "activeWorkflowId": "workflow-a",
                "rootWorkflows": [{"id": "workflow-a", "document": {"nodes": [], "edges": [], "variables": {}}}],
                "groups": [],
            }
            second = {**first, "revision": 2, "activeWorkflowId": "workflow-b"}
            with patch("api.routes.WORKFLOW_WORKSPACE_FILE", path):
                _write_json_atomic(path, first, backup_count=2)
                _write_json_atomic(path, second, backup_count=2)
                path.write_text("not-json", encoding="utf-8")
                loaded = _read_workflow_workspace()

            self.assertEqual(loaded["revision"], 1)
            self.assertEqual(loaded["activeWorkflowId"], "workflow-a")

    def test_canvas_id_rejects_path_traversal(self):
        with self.assertRaises(HTTPException):
            _canvas_dir("../outside")

    def test_canvas_location_reports_managed_path(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            canvases = root / "canvases"
            canvas_id = "canvas-location-01"
            with patch("api.routes.DATA_DIR", root), patch("api.routes.CANVASES_DIR", canvases):
                _write_json_atomic(_canvas_file(canvas_id), {"id": canvas_id, "title": "位置测试"})
                location = _canvas_location(canvas_id)

            self.assertEqual(location["canvasId"], canvas_id)
            self.assertEqual(Path(location["canvasDir"]), canvases / canvas_id)

    def test_canvas_permanent_delete_requires_trash_and_removes_owned_files(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            canvases = root / "canvases"
            assets = root / "assets"
            canvas_id = "canvas-purge-01"
            with patch("api.routes.CANVASES_DIR", canvases), patch("api.routes.ASSETS_DIR", assets):
                _write_json_atomic(_canvas_file(canvas_id), {"id": canvas_id, "metadata": {"deleted": False}})
                with self.assertRaises(HTTPException) as error:
                    asyncio.run(purge_canvas(canvas_id))
                self.assertEqual(error.exception.status_code, 409)

                _write_json_atomic(_canvas_file(canvas_id), {"id": canvas_id, "metadata": {"deleted": True}})
                asset_folder = assets / "canvases" / canvas_id
                asset_folder.mkdir(parents=True)
                (asset_folder / "preview.webp").write_bytes(b"preview")

                result = asyncio.run(purge_canvas(canvas_id))

                self.assertTrue(result["deleted"])
                self.assertFalse((canvases / canvas_id).exists())
                self.assertFalse(asset_folder.exists())

    def test_gallery_metadata_cannot_reference_file_outside_outputs(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            outputs = root / "outputs"
            outputs.mkdir()
            outside = root / "outside.txt"
            outside.write_text("keep", encoding="utf-8")
            with patch("api.routes.OUTPUTS_DIR", outputs):
                resolved = _output_path_from_metadata("job-1", {"path": str(outside)})
            self.assertIsNone(resolved)
            self.assertTrue(outside.exists())

    def test_storage_copy_excludes_logs_and_verifies_files(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "source"
            target = root / "target"
            (source / "canvases" / "canvas-01").mkdir(parents=True)
            (source / "logs").mkdir()
            (source / "canvases" / "canvas-01" / "document.json").write_text("{}", encoding="utf-8")
            (source / "logs" / "backend.log").write_text("runtime", encoding="utf-8")

            _copy_runtime_data(source, target)

            self.assertTrue((target / "canvases" / "canvas-01" / "document.json").exists())
            self.assertFalse((target / "logs").exists())

    def test_storage_target_rejects_nested_or_non_empty_folder(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "source"
            source.mkdir()
            with patch("api.routes.DATA_DIR", source):
                with self.assertRaises(HTTPException):
                    _validate_storage_target(str(source / "nested"))
                with self.assertRaises(HTTPException):
                    _validate_storage_target(str(root))

                non_empty = root / "non-empty"
                non_empty.mkdir()
                (non_empty / "file.txt").write_text("x", encoding="utf-8")
                with self.assertRaises(HTTPException):
                    _validate_storage_target(str(non_empty))

    def test_desktop_helper_metadata_accepts_loopback_configuration(self):
        with TemporaryDirectory() as folder:
            metadata_path = Path(folder) / "desktop-helper.json"
            metadata_path.write_text(json.dumps({"host": "127.0.0.1", "port": 39765, "token": "test-token"}), encoding="utf-8")
            with patch("api.routes.DESKTOP_HELPER_METADATA_FILE", metadata_path):
                metadata = _read_desktop_helper_metadata()

            self.assertEqual(metadata["port"], 39765)


if __name__ == "__main__":
    unittest.main()
