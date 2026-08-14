import json
import os
import shutil
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[1]
APP_DIR = BACKEND_DIR.parent
PROJECT_DIR = APP_DIR.parent
DATA_LOCATION_FILE = PROJECT_DIR / ".mojing-data-location.json"


def _read_persisted_data_dir() -> Path | None:
    if not DATA_LOCATION_FILE.exists():
        return None
    try:
        payload = json.loads(DATA_LOCATION_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    configured = payload.get("dataDir") if isinstance(payload, dict) else None
    if not isinstance(configured, str) or not configured.strip():
        return None
    return Path(configured).expanduser().resolve()


def resolve_data_dir() -> Path:
    configured = os.getenv("MOJING_DATA_DIR")
    if configured and configured.strip():
        return Path(configured).expanduser().resolve()
    return _read_persisted_data_dir() or (PROJECT_DIR / "data").resolve()


def persist_data_dir(path: Path) -> None:
    DATA_LOCATION_FILE.parent.mkdir(parents=True, exist_ok=True)
    temp_path = DATA_LOCATION_FILE.with_suffix(f"{DATA_LOCATION_FILE.suffix}.tmp")
    temp_path.write_text(
        json.dumps({"version": 1, "dataDir": str(path.resolve())}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    os.replace(temp_path, DATA_LOCATION_FILE)


DATA_DIR = resolve_data_dir()
CONFIG_DIR = DATA_DIR / "config"
DB_DIR = DATA_DIR / "db"
INPUTS_DIR = DATA_DIR / "inputs"
OUTPUTS_DIR = DATA_DIR / "outputs"
LOGS_DIR = DATA_DIR / "logs"
ASSETS_DIR = DATA_DIR / "assets"
THUMBS_DIR = ASSETS_DIR / "thumbs"
TRASH_DIR = DATA_DIR / "trash"
WORKFLOWS_DIR = DATA_DIR / "workflows"
CANVASES_DIR = DATA_DIR / "canvases"


def ensure_runtime_dirs() -> None:
    for path in (CONFIG_DIR, DB_DIR, INPUTS_DIR, OUTPUTS_DIR, LOGS_DIR, ASSETS_DIR, THUMBS_DIR, TRASH_DIR, WORKFLOWS_DIR, CANVASES_DIR):
        path.mkdir(parents=True, exist_ok=True)
    migrate_legacy_runtime_data()


def legacy_config_path() -> Path:
    return BACKEND_DIR / "api_config.json"


def _directory_is_empty(path: Path) -> bool:
    return not path.exists() or not any(path.iterdir())


def _copy_tree_if_empty(source: Path, target: Path) -> None:
    if not source.exists() or not source.is_dir() or not _directory_is_empty(target):
        return
    shutil.copytree(source, target, dirs_exist_ok=True)


def migrate_legacy_runtime_data() -> None:
    _copy_tree_if_empty(BACKEND_DIR / "db", DB_DIR)
    _copy_tree_if_empty(BACKEND_DIR / "inputs", INPUTS_DIR)
    _copy_tree_if_empty(BACKEND_DIR / "outputs", OUTPUTS_DIR)
    _copy_tree_if_empty(BACKEND_DIR / "assets", ASSETS_DIR)
    _copy_tree_if_empty(BACKEND_DIR / "trash", TRASH_DIR)
    _copy_tree_if_empty(BACKEND_DIR / "workflows", WORKFLOWS_DIR)
    _copy_tree_if_empty(BACKEND_DIR / "canvases", CANVASES_DIR)

    old_config = legacy_config_path()
    new_config = CONFIG_DIR / "api_config.json"
    if old_config.exists() and not new_config.exists():
        shutil.copy2(old_config, new_config)
