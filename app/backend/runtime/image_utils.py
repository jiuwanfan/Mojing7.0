import base64
from pathlib import Path
from urllib import request

from runtime.base import RuntimeContext
from runtime.managed_files import ManagedPathError, resolve_managed_path
from runtime.paths import ASSETS_DIR, INPUTS_DIR, OUTPUTS_DIR


SIZE_PIXELS_BY_RESOLUTION = {
    "auto": 1024,
    "自动": 1024,
    "512px": 512,
    "1K": 1024,
    "2K": 2048,
    "4K": 4096,
}

GPT_IMAGE_SIZE_BY_RESOLUTION = {
    "auto": "1024x1024",
    "自动": "1024x1024",
    "512px": "1024x1024",
    "1K": "1024x1024",
    "2K": "1024x1024",
    "4K": "1536x1024",
}

RATIO_MULTIPLIERS = {
    "auto": (1.0, 1.0),
    "1:1": (1.0, 1.0),
    "1:4": (0.25, 1.0),
    "1:8": (0.125, 1.0),
    "2:3": (0.667, 1.0),
    "3:2": (1.0, 0.667),
    "3:4": (0.75, 1.0),
    "4:1": (1.0, 0.25),
    "4:3": (1.0, 0.75),
    "4:5": (0.8, 1.0),
    "5:4": (1.0, 0.8),
    "8:1": (1.0, 0.125),
    "9:16": (0.5625, 1.0),
    "16:9": (1.0, 0.5625),
    "21:9": (1.0, 0.429),
}

MIME_BY_SUFFIX = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".bmp": "image/bmp",
}


def image_size_from_resolution(resolution: str, ratio: str = "1:1") -> tuple[int, int, str]:
    base_px = SIZE_PIXELS_BY_RESOLUTION.get(resolution, 1024)
    rw, rh = RATIO_MULTIPLIERS.get(ratio, (1.0, 1.0))
    width = max(512, (int(base_px * rw) // 32) * 32)
    height = max(512, (int(base_px * rh) // 32) * 32)
    return width, height, f"{width}x{height}"


def gpt_image_size_from_resolution(resolution: str) -> str:
    return GPT_IMAGE_SIZE_BY_RESOLUTION.get(resolution, "1024x1024")


def _decode_base64_image(encoded: str) -> bytes:
    if encoded.startswith("data:"):
        encoded = encoded.split(",", 1)[-1]
    return base64.b64decode(encoded)


def _download_image(image_url: str) -> bytes:
    with request.urlopen(image_url, timeout=180) as response:
        return response.read()


def decode_image_response(payload: dict, *, provider_name: str = "Image API") -> bytes:
    data = payload.get("data")
    if isinstance(data, list) and data:
        item = data[0]
        if isinstance(item, dict):
            encoded = item.get("b64_json") or item.get("base64") or item.get("image")
            if isinstance(encoded, str) and encoded:
                return _decode_base64_image(encoded)
            image_url = item.get("url") or item.get("image_url")
            if isinstance(image_url, str) and image_url:
                return _download_image(image_url)

    encoded = payload.get("b64_json") or payload.get("base64") or payload.get("image")
    if isinstance(encoded, str) and encoded:
        return _decode_base64_image(encoded)

    image_url = payload.get("url") or payload.get("image_url")
    if isinstance(image_url, str) and image_url:
        return _download_image(image_url)

    choices = payload.get("choices")
    if isinstance(choices, list) and choices:
        first = choices[0] if isinstance(choices[0], dict) else {}
        message = first.get("message", {}) if isinstance(first, dict) else {}
        content = message.get("content", "") if isinstance(message, dict) else ""
        if isinstance(content, str) and content.strip():
            try:
                return _decode_base64_image(content.strip())
            except Exception:
                pass

    raise RuntimeError(f"{provider_name} response did not include image data")


def encode_image_to_data_uri(image_path: str) -> str:
    try:
        path = resolve_managed_path(
            image_path,
            (INPUTS_DIR, ASSETS_DIR, OUTPUTS_DIR),
            must_exist=True,
            require_file=True,
        )
    except ManagedPathError as exc:
        raise RuntimeError("Reference image is unavailable or outside managed storage") from exc
    encoded = base64.b64encode(path.read_bytes()).decode("utf-8")
    mime = MIME_BY_SUFFIX.get(path.suffix.lower(), "image/png")
    return f"data:{mime};base64,{encoded}"


def collect_reference_images(context: RuntimeContext, *, count: int = 5) -> list[dict]:
    refs = []
    for index in range(1, count + 1):
        image_data = context.inputs.get(f"image{index}")
        if not image_data:
            continue
        if isinstance(image_data, dict):
            path = image_data.get("path") or image_data.get("url") or ""
        elif isinstance(image_data, str):
            path = image_data
        else:
            continue
        if not path:
            continue
        try:
            refs.append(
                {
                    "data_uri": encode_image_to_data_uri(path),
                    "inprompt": str(context.inputs.get(f"image{index}_inprompt") or ""),
                }
            )
        except Exception:
            continue
    return refs


def collect_reference_image_files(context: RuntimeContext, *, count: int = 5) -> list[dict]:
    refs = []
    for index in range(1, count + 1):
        image_data = context.inputs.get(f"image{index}")
        if not image_data:
            continue
        if isinstance(image_data, dict):
            path_value = image_data.get("path") or ""
            mime_value = image_data.get("mime") or ""
        elif isinstance(image_data, str):
            path_value = image_data
            mime_value = ""
        else:
            continue

        try:
            path = resolve_managed_path(
                str(path_value),
                (INPUTS_DIR, ASSETS_DIR, OUTPUTS_DIR),
                must_exist=True,
                require_file=True,
            )
        except ManagedPathError:
            continue
        mime = str(mime_value) or MIME_BY_SUFFIX.get(path.suffix.lower(), "image/png")
        refs.append(
            {
                "path": str(path),
                "filename": path.name,
                "mime": mime,
                "content": path.read_bytes(),
                "inprompt": str(context.inputs.get(f"image{index}_inprompt") or ""),
            }
        )
    return refs
