import base64
import json
import os
import re
import uuid
from pathlib import Path
from urllib import error, request

from runtime.paths import CONFIG_DIR, legacy_config_path
from runtime.secret_store import protect_secret, unprotect_secret


# UI-configurable API settings (overrides .env)
_CONFIG_PATH = CONFIG_DIR / "api_config.json"
_LEGACY_CONFIG_PATH = legacy_config_path()
_DEFAULT_MODELS = {
    "gpt_image": "gpt-image-2",
    "gemini": "gemini-2.5-flash-lite",
    "nanobanana": "NanoBanana2",
    "nanobanana_pro": "NanoBanana Pro",
    "vision": "gemini-2.5-flash",
    "image_endpoint": "/images/generations",
    "gpt_image_edit_endpoint": "/images/edits",
}


def redact_sensitive(value: str) -> str:
    redacted = re.sub(r"sk-[A-Za-z0-9_*.\-]{8,}", "sk-***", value)
    redacted = re.sub(r"(Bearer\s+)[A-Za-z0-9._\-]{8,}", r"\1***", redacted, flags=re.IGNORECASE)
    redacted = re.sub(r"(?i)(?:[A-Z]:\\|/)(?:[^\s:'\"<>|]+[\\/])+[^\s:'\"<>|]+", "[local path]", redacted)
    return redacted


def _write_config_atomic(data: dict) -> None:
    _CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    temp_path = _CONFIG_PATH.with_name(f".{_CONFIG_PATH.name}.{uuid.uuid4().hex}.tmp")
    temp_path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(temp_path, _CONFIG_PATH)


def _ui_config() -> dict:
    """Read UI-saved API configuration, returns {} if not set."""
    for path in (_CONFIG_PATH, _LEGACY_CONFIG_PATH):
        try:
            if path.exists():
                data = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    encrypted = data.get("api_key_encrypted")
                    if isinstance(encrypted, str) and encrypted:
                        data["api_key"] = unprotect_secret(encrypted)
                    elif isinstance(data.get("api_key"), str) and data.get("api_key"):
                        migrated = dict(data)
                        migrated["api_key_encrypted"] = protect_secret(str(migrated.pop("api_key")))
                        _write_config_atomic(migrated)
                    return data
        except Exception:
            pass
    return {}


def _model_config() -> dict:
    configured = _ui_config().get("models", {})
    if not isinstance(configured, dict):
        configured = {}
    return {**_DEFAULT_MODELS, **{key: str(value).strip() for key, value in configured.items() if str(value).strip()}}


def save_ui_config(api_key: str | None = None, base_url: str | None = None, models: dict | None = None) -> None:
    """Save or update UI API configuration. None means keep existing."""
    current = _ui_config()
    if api_key is not None:
        current.pop("api_key", None)
        if api_key:
            current["api_key_encrypted"] = protect_secret(api_key)
        else:
            current.pop("api_key_encrypted", None)
    if base_url is not None:
        current["base_url"] = base_url.rstrip("/")
    if models is not None:
        existing_models = current.get("models", {})
        if not isinstance(existing_models, dict):
            existing_models = {}
        clean_models = {key: str(value).strip() for key, value in models.items() if str(value).strip()}
        current["models"] = {**existing_models, **clean_models}
    current.pop("api_key", None)
    _write_config_atomic(current)


def get_ui_config() -> dict:
    """Return current config with masked key for UI display."""
    cfg = dict(_ui_config())
    key = cfg.get("api_key", "")
    if key and len(key) > 8:
        cfg["api_key"] = key[:6] + "***" + key[-4:]
    cfg.pop("api_key_encrypted", None)
    cfg["api_key_configured"] = bool(key)
    cfg["models"] = _model_config()
    return cfg


def model_value(name: str) -> str:
    return _model_config().get(name, _DEFAULT_MODELS.get(name, "")).strip()


def _env_files() -> list[Path]:
    backend_dir = Path(__file__).parents[1]
    app_dir = backend_dir.parent
    project_dir = app_dir.parent
    return [
        CONFIG_DIR / ".env",
        backend_dir / ".env",
        app_dir / ".env",
        project_dir / ".env",
    ]


def _env_value(*names: str) -> str:
    for name in names:
        value = os.getenv(name, "").strip()
        if value:
            return value

    for env_file in _env_files():
        if not env_file.exists():
            continue
        for line in env_file.read_text(encoding="utf-8").splitlines():
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            name, _, value = line.partition("=")
            if name.strip() in names:
                return value.strip().strip("\"'")
    return ""


def env_value(*names: str) -> str:
    return _env_value(*names)


def api_base(*names: str, default: str = "https://api.openai.com/v1") -> str:
    # Priority: UI config > env var > .env > default
    ui = _ui_config()
    if ui.get("base_url"):
        return ui["base_url"].rstrip("/")
    return (_env_value(*names) or default).rstrip("/")


def api_key(*names: str) -> str:
    key_names = names or ("OPENAI_API_KEY",)
    # Priority: UI config > env var > .env
    ui = _ui_config()
    if ui.get("api_key"):
        return ui["api_key"]
    key = _env_value(*key_names)
    if key:
        return key
    raise RuntimeError("未配置 API Key，请在“设置 > API”中填写并保存。")


def post_json(
    path: str,
    payload: dict,
    *,
    api_key_names: tuple[str, ...] = ("OPENAI_API_KEY",),
    api_base_names: tuple[str, ...] = ("OPENAI_BASE_URL",),
    default_base: str = "https://api.openai.com/v1",
) -> dict:
    body = json.dumps(payload).encode("utf-8")
    req = request.Request(
        f"{api_base(*api_base_names, default=default_base)}{path}",
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {api_key(*api_key_names)}",
            "Content-Type": "application/json",
        },
    )
    try:
        with request.urlopen(req, timeout=180) as response:
            return json.loads(response.read().decode("utf-8"))
    except error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"OpenAI API error {exc.code}: {redact_sensitive(detail)}") from exc


def post_multipart(
    path: str,
    fields: dict,
    files: list[dict],
    *,
    api_key_names: tuple[str, ...] = ("OPENAI_API_KEY",),
    api_base_names: tuple[str, ...] = ("OPENAI_BASE_URL",),
    default_base: str = "https://api.openai.com/v1",
) -> dict:
    boundary = f"----mojing-{uuid.uuid4().hex}"
    chunks: list[bytes] = []

    for name, value in fields.items():
        if value is None:
            continue
        chunks.extend(
            [
                f"--{boundary}\r\n".encode("utf-8"),
                f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode("utf-8"),
                str(value).encode("utf-8"),
                b"\r\n",
            ]
        )

    for item in files:
        field_name = str(item["field_name"])
        filename = str(item["filename"])
        content_type = str(item.get("content_type") or "application/octet-stream")
        content = item["content"]
        if not isinstance(content, bytes):
            raise TypeError("multipart file content must be bytes")
        chunks.extend(
            [
                f"--{boundary}\r\n".encode("utf-8"),
                (
                    f'Content-Disposition: form-data; name="{field_name}"; '
                    f'filename="{filename}"\r\n'
                ).encode("utf-8"),
                f"Content-Type: {content_type}\r\n\r\n".encode("utf-8"),
                content,
                b"\r\n",
            ]
        )

    chunks.append(f"--{boundary}--\r\n".encode("utf-8"))
    body = b"".join(chunks)
    req = request.Request(
        f"{api_base(*api_base_names, default=default_base)}{path}",
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {api_key(*api_key_names)}",
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "Content-Length": str(len(body)),
        },
    )
    try:
        with request.urlopen(req, timeout=180) as response:
            return json.loads(response.read().decode("utf-8"))
    except error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"OpenAI API error {exc.code}: {redact_sensitive(detail)}") from exc


def chat_completion(
    messages: list[dict],
    *,
    model: str,
    temperature: float = 0.7,
    max_tokens: int = 2048,
    api_key_names: tuple[str, ...] = ("OPENAI_API_KEY", "NANOBANANA_API_KEY"),
    api_base_names: tuple[str, ...] = ("OPENAI_BASE_URL", "NANOBANANA_BASE_URL"),
) -> str:
    payload = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    response = post_json(
        "/chat/completions",
        payload,
        api_key_names=api_key_names,
        api_base_names=api_base_names,
        default_base="https://api.openai.com/v1",
    )
    choices = response.get("choices")
    if isinstance(choices, list) and choices:
        message = choices[0].get("message") if isinstance(choices[0], dict) else None
        content = message.get("content") if isinstance(message, dict) else None
        if isinstance(content, str) and content.strip():
            return content.strip()
    return response_text(response)


def response_text(payload: dict) -> str:
    if isinstance(payload.get("output_text"), str):
        return payload["output_text"]

    chunks: list[str] = []
    for item in payload.get("output", []):
        for content in item.get("content", []):
            text = content.get("text")
            if isinstance(text, str):
                chunks.append(text)
    return "\n".join(chunks).strip()


def image_bytes(payload: dict) -> bytes:
    data = payload.get("data") or []
    if not data:
        raise RuntimeError("OpenAI image response did not include image data")
    encoded = data[0].get("b64_json")
    if isinstance(encoded, str) and encoded:
        return base64.b64decode(encoded)

    image_url = data[0].get("url") or data[0].get("image_url")
    if isinstance(image_url, str) and image_url:
        with request.urlopen(image_url, timeout=180) as response:
            return response.read()

    raise RuntimeError("OpenAI image response did not include image data")
