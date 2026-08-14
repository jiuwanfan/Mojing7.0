from __future__ import annotations

import argparse
import json
import logging
import os
import secrets
import shutil
import subprocess
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse


PICKER_TIMEOUT_SECONDS = 180
MAX_BODY_BYTES = 128 * 1024


def write_json_atomic(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(f"{path.suffix}.tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    os.replace(temporary, path)


class PickerJob:
    def __init__(self, logs_dir: Path, initial_path: str | None):
        self.id = uuid.uuid4().hex
        self.logs_dir = logs_dir
        self.result_path = logs_dir / f"desktop-picker-{self.id}.txt"
        self.initial_path = initial_path or ""
        self.process: subprocess.Popen | None = None
        self.status = "pending"
        self.path: str | None = None
        self.message: str | None = None
        self.created_at = time.monotonic()
        self.lock = threading.Lock()

    def start(self, powershell: str, log_path: Path) -> None:
        script = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms

$owner = New-Object System.Windows.Forms.Form
$owner.StartPosition = 'CenterScreen'
$owner.ShowInTaskbar = $false
$owner.TopMost = $true
$owner.FormBorderStyle = 'None'
$owner.Width = 1
$owner.Height = 1
$owner.Opacity = 0
$owner.Show()
$owner.Activate()

$dialog = New-Object System.Windows.Forms.FolderBrowserDialog
$dialog.Description = '选择 MoJing 数据目录'
$dialog.ShowNewFolderButton = $true
$initial = $env:MOJING_PICKER_INITIAL
if ($initial -and (Test-Path -LiteralPath $initial -PathType Container)) {
  $dialog.SelectedPath = $initial
}

$selected = ''
try {
  if ($dialog.ShowDialog($owner) -eq [System.Windows.Forms.DialogResult]::OK) {
    $selected = $dialog.SelectedPath
  }
  [System.IO.File]::WriteAllText($env:MOJING_PICKER_RESULT, $selected, [System.Text.Encoding]::UTF8)
}
catch {
  [System.IO.File]::WriteAllText($env:MOJING_PICKER_RESULT, ('ERROR:' + $_.Exception.Message), [System.Text.Encoding]::UTF8)
  exit 1
}
finally {
  $dialog.Dispose()
  $owner.Close()
  $owner.Dispose()
}
"""
        environment = os.environ.copy()
        environment["MOJING_PICKER_INITIAL"] = self.initial_path
        environment["MOJING_PICKER_RESULT"] = str(self.result_path)
        log_handle = log_path.open("ab")
        startup_info = None
        if os.name == "nt":
            startup_info = subprocess.STARTUPINFO()
            startup_info.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            startup_info.wShowWindow = 1  # SW_SHOWNORMAL
        try:
            self.process = subprocess.Popen(
                [powershell, "-NoLogo", "-NoProfile", "-STA", "-Command", script],
                stdin=subprocess.DEVNULL,
                stdout=log_handle,
                stderr=subprocess.STDOUT,
                env=environment,
                startupinfo=startup_info,
                # A dedicated interactive console gives WinForms a visible
                # desktop/window station even though the helper server itself
                # is launched without a console.
                creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0),
            )
        finally:
            log_handle.close()

    def _cleanup_result(self) -> None:
        try:
            self.result_path.unlink(missing_ok=True)
        except OSError:
            pass

    def refresh(self) -> None:
        with self.lock:
            if self.status != "pending":
                return
            if self.result_path.exists():
                try:
                    result = self.result_path.read_text(encoding="utf-8-sig").strip()
                except OSError as exc:
                    self.status = "error"
                    self.message = str(exc)
                    return
                self._cleanup_result()
                if result.startswith("ERROR:"):
                    self.status = "error"
                    self.message = result[6:].strip() or "系统目录选择器失败"
                elif result:
                    self.status = "selected"
                    self.path = str(Path(result).expanduser().resolve())
                else:
                    self.status = "cancelled"
                return

            if self.process is not None and self.process.poll() is not None:
                self.status = "error"
                self.message = "系统目录选择器意外退出"
                return
            if time.monotonic() - self.created_at > PICKER_TIMEOUT_SECONDS:
                self._terminate_process()
                self.status = "expired"
                self.message = "目录选择器超时，请重试"

    def _terminate_process(self) -> None:
        process = self.process
        if process is None or process.poll() is not None:
            return
        try:
            if os.name == "nt":
                result = subprocess.run(
                    ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    check=False,
                    timeout=5,
                )
                if result.returncode != 0:
                    process.kill()
            else:
                process.terminate()
        except (OSError, subprocess.SubprocessError):
            try:
                process.kill()
            except OSError:
                pass

    def cancel(self) -> None:
        with self.lock:
            if self.status == "pending":
                self._terminate_process()
                self._cleanup_result()
                self.status = "cancelled"

    def payload(self) -> dict:
        self.refresh()
        with self.lock:
            return {
                "requestId": self.id,
                "status": self.status,
                "path": self.path,
                "message": self.message,
            }


class HelperState:
    def __init__(self, data_dir: Path, token: str):
        self.data_dir = data_dir.resolve()
        self.logs_dir = self.data_dir / "logs"
        self.logs_dir.mkdir(parents=True, exist_ok=True)
        self.token = token
        self.jobs: dict[str, PickerJob] = {}
        self.lock = threading.Lock()
        self.log_path = self.logs_dir / "desktop-helper.log"
        self.powershell = os.getenv("SystemRoot", r"C:\Windows") + r"\System32\WindowsPowerShell\v1.0\powershell.exe"

    def start_picker(self, initial_path: str | None) -> PickerJob:
        with self.lock:
            self._refresh_jobs()
            if any(job.status == "pending" for job in self.jobs.values()):
                raise RuntimeError("已有一个目录选择器正在运行")
            job = PickerJob(self.logs_dir, initial_path)
            job.start(self.powershell, self.log_path)
            self.jobs[job.id] = job
            return job

    def get_job(self, request_id: str) -> PickerJob | None:
        with self.lock:
            self._refresh_jobs()
            return self.jobs.get(request_id)

    def cancel_job(self, request_id: str) -> PickerJob | None:
        with self.lock:
            job = self.jobs.get(request_id)
            if job:
                job.cancel()
            return job

    def _refresh_jobs(self) -> None:
        for job in self.jobs.values():
            job.refresh()
        finished = [
            request_id
            for request_id, job in self.jobs.items()
            if job.status in {"selected", "cancelled", "error", "expired"}
            and time.monotonic() - job.created_at > 300
        ]
        for request_id in finished:
            self.jobs.pop(request_id, None)

    def open_folder(self, path: str) -> None:
        target = Path(path).expanduser().resolve()
        if not target.exists() or not target.is_dir():
            raise RuntimeError("保存位置不存在")
        explorer = shutil.which("explorer.exe") or str(Path(os.getenv("WINDIR", r"C:\Windows")) / "explorer.exe")
        if not Path(explorer).exists():
            raise RuntimeError("Windows 文件管理器不可用")
        # This process runs in the interactive desktop session. Do not use
        # CREATE_NO_WINDOW here: Explorer must be able to create a visible
        # foreground window for the current user.
        subprocess.Popen(
            [explorer, str(target)],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )


class HelperRequestHandler(BaseHTTPRequestHandler):
    server: "DesktopHelperServer"

    def log_message(self, format: str, *args: object) -> None:
        logging.info("%s - %s", self.address_string(), format % args)

    @property
    def state(self) -> HelperState:
        return self.server.state

    def _authorized(self) -> bool:
        provided = self.headers.get("X-MoJing-Token", "")
        return secrets.compare_digest(provided, self.state.token)

    def _json_response(self, status: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", "0") or "0")
        if length < 0 or length > MAX_BODY_BYTES:
            raise ValueError("请求体过大")
        raw = self.rfile.read(length) if length else b"{}"
        payload = json.loads(raw.decode("utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("请求参数无效")
        return payload

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/health":
            self._json_response(200, {"ok": True, "pid": os.getpid()})
            return
        if not self._authorized():
            self._json_response(401, {"detail": "桌面助手鉴权失败"})
            return
        if parsed.path.startswith("/pick-directory/status/"):
            request_id = parsed.path.rsplit("/", 1)[-1]
            job = self.state.get_job(request_id)
            if not job:
                self._json_response(404, {"detail": "目录选择请求不存在"})
                return
            self._json_response(200, job.payload())
            return
        self._json_response(404, {"detail": "桌面助手接口不存在"})

    def do_POST(self) -> None:
        if not self._authorized():
            self._json_response(401, {"detail": "桌面助手鉴权失败"})
            return
        parsed = urlparse(self.path)
        try:
            payload = self._read_json()
            if parsed.path == "/open-folder":
                path = payload.get("path")
                if not isinstance(path, str) or not path.strip():
                    raise ValueError("打开位置缺少路径")
                self.state.open_folder(path)
                self._json_response(200, {"ok": True})
                return
            if parsed.path == "/pick-directory/start":
                initial_path = payload.get("initialPath")
                if initial_path is not None and not isinstance(initial_path, str):
                    raise ValueError("初始目录无效")
                job = self.state.start_picker(initial_path)
                self._json_response(202, {"requestId": job.id, "status": "pending"})
                return
            if parsed.path.startswith("/pick-directory/cancel/"):
                request_id = parsed.path.rsplit("/", 1)[-1]
                job = self.state.cancel_job(request_id)
                if not job:
                    self._json_response(404, {"detail": "目录选择请求不存在"})
                    return
                self._json_response(200, job.payload())
                return
            self._json_response(404, {"detail": "桌面助手接口不存在"})
        except ValueError as exc:
            self._json_response(400, {"detail": str(exc)})
        except RuntimeError as exc:
            self._json_response(409, {"detail": str(exc)})
        except (OSError, subprocess.SubprocessError) as exc:
            logging.exception("Desktop helper operation failed")
            self._json_response(500, {"detail": str(exc)})


class DesktopHelperServer(ThreadingHTTPServer):
    allow_reuse_address = True

    def __init__(self, address: tuple[str, int], state: HelperState):
        self.state = state
        super().__init__(address, HelperRequestHandler)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="MoJing interactive desktop helper")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--data-dir", required=True)
    parser.add_argument("--token", required=True)
    parser.add_argument("--metadata-path", required=True)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    data_dir = Path(args.data_dir).expanduser().resolve()
    state = HelperState(data_dir, args.token)
    logging.basicConfig(
        filename=state.log_path,
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        encoding="utf-8",
    )
    server = DesktopHelperServer((args.host, args.port), state)
    metadata_path = Path(args.metadata_path).expanduser().resolve()
    write_json_atomic(
        metadata_path,
        {
            "pid": os.getpid(),
            "host": args.host,
            "port": args.port,
            "token": args.token,
        },
    )
    logging.info("MoJing desktop helper listening on %s:%s", args.host, args.port)
    try:
        server.serve_forever(poll_interval=0.2)
    finally:
        server.server_close()
        try:
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
            if metadata.get("pid") == os.getpid():
                metadata_path.unlink(missing_ok=True)
        except (OSError, json.JSONDecodeError):
            pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
