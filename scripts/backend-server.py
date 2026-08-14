from pathlib import Path
import argparse
import json
import os
import sys

sys.dont_write_bytecode = True
os.environ.setdefault("PYTHONDONTWRITEBYTECODE", "1")

import uvicorn


FROZEN = bool(getattr(sys, "frozen", False))
ROOT = Path(sys.executable).resolve().parent if FROZEN else Path(__file__).resolve().parents[1]
BACKEND_DIR = Path(getattr(sys, "_MEIPASS", ROOT / "app" / "backend")) if FROZEN else ROOT / "app" / "backend"

parser = argparse.ArgumentParser(description="MoJing local backend server")
parser.add_argument("--host", default=os.getenv("MOJING_HOST", "127.0.0.1"))
parser.add_argument("--port", type=int, default=int(os.getenv("MOJING_PORT", "8000")))
parser.add_argument("--data-dir", default=os.getenv("MOJING_DATA_DIR"))
args = parser.parse_args()
if args.data_dir:
    os.environ["MOJING_DATA_DIR"] = str(Path(args.data_dir).expanduser().resolve())

os.chdir(BACKEND_DIR)
sys.path.insert(0, str(BACKEND_DIR))

from runtime.paths import DATA_DIR


LOG_DIR = DATA_DIR / "logs"

LOG_DIR.mkdir(parents=True, exist_ok=True)
log_path = LOG_DIR / "uvicorn.detached.log"
pid_path = LOG_DIR / "backend.pid.json"
if log_path.exists() and log_path.stat().st_size > 1024 * 1024:
    rotated = LOG_DIR / "uvicorn.detached.1.log"
    if rotated.exists():
        rotated.unlink()
    log_path.replace(rotated)
log_file = log_path.open("a", encoding="utf-8", buffering=1)
sys.stdout = log_file
sys.stderr = log_file

host = args.host
port = args.port

pid_path.write_text(
    json.dumps({
        "pid": os.getpid(),
        "host": host,
        "port": port,
        "session_token": os.getenv("MOJING_SESSION_TOKEN", ""),
        "app_version": os.getenv("MOJING_APP_VERSION", "7.0.0"),
    }),
    encoding="utf-8",
)

try:
    uvicorn.run("main:app", host=host, port=port, log_level="info")
finally:
    try:
        current = json.loads(pid_path.read_text(encoding="utf-8"))
        if current.get("pid") == os.getpid():
            pid_path.unlink(missing_ok=True)
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        pass
