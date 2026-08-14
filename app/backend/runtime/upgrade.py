import json
import os
import shutil
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from runtime.paths import CANVASES_DIR, CONFIG_DIR, DATA_DIR, DB_DIR, WORKFLOWS_DIR


SCHEMA_VERSION = 2


def prepare_data_upgrade(app_version: str) -> Path | None:
    manifest_path = CONFIG_DIR / "data-schema.json"
    current = _read_manifest(manifest_path)
    if int(current.get("schemaVersion") or 0) >= SCHEMA_VERSION:
        return None

    backup_path = None
    if _has_user_data():
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        backup_path = DATA_DIR / "backups" / f"before-{app_version}-{stamp}"
        backup_path.mkdir(parents=True, exist_ok=False)
        _copy_directory(WORKFLOWS_DIR, backup_path / "workflows")
        _copy_directory(CANVASES_DIR, backup_path / "canvases")
        _copy_directory(CONFIG_DIR, backup_path / "config", exclude={"data-schema.json"})
        database = DB_DIR / "jobs.sqlite3"
        if database.exists():
            destination = backup_path / "db" / "jobs.sqlite3"
            destination.parent.mkdir(parents=True, exist_ok=True)
            with sqlite3.connect(database) as source, sqlite3.connect(destination) as target:
                source.backup(target)
        (backup_path / "backup.json").write_text(
            json.dumps(
                {
                    "createdAt": datetime.now(timezone.utc).isoformat(),
                    "fromSchemaVersion": int(current.get("schemaVersion") or 0),
                    "toSchemaVersion": SCHEMA_VERSION,
                    "appVersion": app_version,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = manifest_path.with_name(f".{manifest_path.name}.tmp")
    temporary.write_text(
        json.dumps(
            {
                "schemaVersion": SCHEMA_VERSION,
                "appVersion": app_version,
                "updatedAt": datetime.now(timezone.utc).isoformat(),
                "lastBackup": str(backup_path) if backup_path else None,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    os.replace(temporary, manifest_path)
    return backup_path


def _read_manifest(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (FileNotFoundError, OSError, json.JSONDecodeError):
        return {}


def _has_user_data() -> bool:
    candidates = (WORKFLOWS_DIR, CANVASES_DIR, CONFIG_DIR, DB_DIR / "jobs.sqlite3")
    return any(path.is_file() or (path.is_dir() and any(path.iterdir())) for path in candidates)


def _copy_directory(source: Path, target: Path, *, exclude: set[str] | None = None) -> None:
    if not source.exists():
        return
    excluded = exclude or set()
    shutil.copytree(source, target, ignore=lambda _folder, names: [name for name in names if name in excluded])
