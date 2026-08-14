import asyncio
import json
import time
from pathlib import Path
from urllib import error, parse, request

from runtime.base import BaseNode, RuntimeContext
from runtime.openai_api import env_value, redact_sensitive


BASE_URL = "https://apihub.agnes-ai.com"
CREATE_ENDPOINT = "/v1/videos"
RESULT_ENDPOINT = "/agnesapi"
DEFAULT_MODEL = "agnes-video-v2.0"
DEFAULT_WIDTH = 1152
DEFAULT_HEIGHT = 768
DEFAULT_NUM_FRAMES = 121
DEFAULT_FRAME_RATE = 24


def _env(name: str, default: str = "") -> str:
    return (env_value(name) or default).strip()


def _agnes_api_key() -> str:
    key = _env("AGNES_AI_API_KEY")
    if key:
        return key
    raise RuntimeError("Missing AGNES_AI_API_KEY. Set it in data/config/.env or the process environment.")


def _int_param(context: RuntimeContext, name: str, default: int, *, minimum: int | None = None, maximum: int | None = None) -> int:
    try:
        value = int(float(context.params.get(name, default)))
    except (TypeError, ValueError):
        value = default
    if minimum is not None:
        value = max(minimum, value)
    if maximum is not None:
        value = min(maximum, value)
    return value


def _float_param(context: RuntimeContext, name: str, default: float, *, minimum: float | None = None, maximum: float | None = None) -> float:
    try:
        value = float(context.params.get(name, default))
    except (TypeError, ValueError):
        value = default
    if minimum is not None:
        value = max(minimum, value)
    if maximum is not None:
        value = min(maximum, value)
    return value


def _normalize_num_frames(value: int) -> int:
    value = max(9, min(441, value))
    if (value - 1) % 8 == 0:
        return value
    return max(9, min(441, ((value - 1) // 8) * 8 + 1))


def _build_prompt(context: RuntimeContext) -> str:
    system_prompt = context.input_or_param("system_prompt")
    user_prompt = context.input_or_param("user_prompt", "prompt")
    return "\n".join(part for part in [system_prompt, user_prompt] if part).strip() or "Generate a cinematic short video."


def _image_url_from_input(value: object) -> str:
    if isinstance(value, dict):
        url = value.get("url") or value.get("image_url") or ""
    else:
        url = value or ""
    url = str(url).strip()
    if url.startswith("http://") or url.startswith("https://"):
        return url
    return ""


def _request_json(method: str, url: str, api_key: str, payload: dict | None = None, *, timeout: int = 180) -> dict:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Authorization": f"Bearer {api_key}"}
    if payload is not None:
        headers["Content-Type"] = "application/json"
    req = request.Request(url, data=data, method=method, headers=headers)
    try:
        with request.urlopen(req, timeout=timeout) as response:
            body = response.read().decode("utf-8")
            return json.loads(body) if body else {}
    except error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Agnes AI API error {exc.code}: {redact_sensitive(detail)}") from exc


def _post_video(payload: dict, api_key: str) -> dict:
    return _request_json("POST", f"{BASE_URL}{CREATE_ENDPOINT}", api_key, payload)


def _get_video_result(video_id: str, model: str, api_key: str) -> dict:
    query = parse.urlencode({"video_id": video_id, "model_name": model})
    return _request_json("GET", f"{BASE_URL}{RESULT_ENDPOINT}?{query}", api_key)


def _download_video(video_url: str) -> bytes:
    with request.urlopen(video_url, timeout=300) as response:
        return response.read()


def _extract_error(payload: dict) -> str:
    error_value = payload.get("error")
    if isinstance(error_value, dict):
        return json.dumps(error_value, ensure_ascii=False)
    if error_value:
        return str(error_value)
    return "Video generation failed."


def _wait_for_video(create_response: dict, model: str, api_key: str, poll_interval: float, poll_timeout: int) -> dict:
    status = str(create_response.get("status") or "").lower()
    if status == "completed" and create_response.get("url"):
        return create_response
    if status == "failed":
        raise RuntimeError(_extract_error(create_response))

    video_id = str(create_response.get("video_id") or "").strip()
    if not video_id:
        raise RuntimeError(f"Agnes AI API response did not include video_id: {redact_sensitive(json.dumps(create_response, ensure_ascii=False))}")

    deadline = time.monotonic() + poll_timeout
    last_response = create_response
    while time.monotonic() < deadline:
        time.sleep(poll_interval)
        last_response = _get_video_result(video_id, model, api_key)
        status = str(last_response.get("status") or "").lower()
        if status == "completed" and last_response.get("url"):
            return last_response
        if status == "failed":
            raise RuntimeError(_extract_error(last_response))

    progress = last_response.get("progress")
    suffix = f" Last progress: {progress}%." if progress is not None else ""
    raise RuntimeError(f"Agnes AI video generation timed out after {poll_timeout}s.{suffix}")


class Node(BaseNode):
    async def run(self, context: RuntimeContext):
        model = str(context.params.get("model") or DEFAULT_MODEL).strip() or DEFAULT_MODEL
        prompt = _build_prompt(context)
        width = _int_param(context, "width", DEFAULT_WIDTH, minimum=256)
        height = _int_param(context, "height", DEFAULT_HEIGHT, minimum=256)
        num_frames = _normalize_num_frames(_int_param(context, "num_frames", DEFAULT_NUM_FRAMES, minimum=9, maximum=441))
        frame_rate = _float_param(context, "frame_rate", DEFAULT_FRAME_RATE, minimum=1, maximum=60)
        poll_interval = _float_param(context, "poll_interval", 5, minimum=1, maximum=30)
        poll_timeout = _int_param(context, "poll_timeout", 220, minimum=30)
        negative_prompt = str(context.params.get("negative_prompt") or "").strip()
        seed = context.params.get("seed")
        mode = str(context.params.get("mode") or "text_to_video").strip()
        image_url = str(context.input_or_param("image_url", "image_url") or "").strip()
        if not image_url:
            image_url = _image_url_from_input(context.inputs.get("image"))
        if mode == "image_to_video" and not image_url:
            raise RuntimeError("Agnes video image_to_video mode requires a public http(s) image URL.")

        payload = {
            "model": model,
            "prompt": prompt,
            "height": height,
            "width": width,
            "num_frames": num_frames,
            "frame_rate": frame_rate,
        }
        if negative_prompt:
            payload["negative_prompt"] = negative_prompt
        if seed not in (None, ""):
            payload["seed"] = _int_param(context, "seed", 0)
        if image_url:
            payload["image"] = image_url
            if mode == "image_to_video":
                payload["mode"] = "ti2vid"

        api_key = _agnes_api_key()
        create_response = await asyncio.to_thread(_post_video, payload, api_key)
        result = await asyncio.to_thread(_wait_for_video, create_response, model, api_key, poll_interval, poll_timeout)
        video_url = str(result.get("url") or "").strip()
        if not video_url:
            raise RuntimeError("Agnes AI video result did not include a video URL.")

        video_bytes = await asyncio.to_thread(_download_video, video_url)
        output = Path(context.output_dir) / f"{context.node_id}_agnes_video.mp4"
        output.write_bytes(video_bytes)

        return {
            "video": {
                "type": "video",
                "path": str(output),
                "url": f"/outputs/{context.job_id}/{output.name}",
                "mime": "video/mp4",
                "prompt": prompt,
                "negative_prompt": negative_prompt,
                "source_url": video_url,
                "task_id": result.get("task_id") or result.get("id") or create_response.get("task_id") or create_response.get("id"),
                "video_id": result.get("video_id") or create_response.get("video_id"),
                "status": result.get("status"),
                "progress": result.get("progress"),
                "seconds": result.get("seconds") or create_response.get("seconds"),
                "size": result.get("size") or create_response.get("size") or f"{width}x{height}",
                "width": width,
                "height": height,
                "num_frames": num_frames,
                "frame_rate": frame_rate,
                "api_endpoint": f"{BASE_URL}{CREATE_ENDPOINT}",
                "result_endpoint": f"{BASE_URL}{RESULT_ENDPOINT}",
                "model": model,
            }
        }
