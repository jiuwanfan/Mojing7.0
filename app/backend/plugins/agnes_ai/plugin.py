import asyncio
import json
from pathlib import Path
from urllib import error, request

from runtime.base import BaseNode, RuntimeContext
from runtime.image_utils import collect_reference_images, decode_image_response, image_size_from_resolution
from runtime.openai_api import env_value, redact_sensitive


BASE_URL = "https://apihub.agnes-ai.com"
ENDPOINT = "/v1/images/generations"
DEFAULT_MODEL = "agnes-image-2.1-flash"


def _env(name: str, default: str = "") -> str:
    return (env_value(name) or default).strip()


def _agnes_api_key() -> str:
    key = _env("AGNES_AI_API_KEY")
    if key:
        return key
    raise RuntimeError("Missing AGNES_AI_API_KEY. Set it in data/config/.env or the process environment.")


def _post_agnes_json(payload: dict, api_key: str) -> dict:
    body = json.dumps(payload).encode("utf-8")
    req = request.Request(
        f"{BASE_URL}{ENDPOINT}",
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
    )
    try:
        with request.urlopen(req, timeout=180) as response:
            return json.loads(response.read().decode("utf-8"))
    except error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Agnes AI API error {exc.code}: {redact_sensitive(detail)}") from exc


def _build_prompt(context: RuntimeContext, refs: list[dict]) -> str:
    system_prompt = context.input_or_param("system_prompt")
    user_prompt = context.input_or_param("user_prompt", "prompt")
    image_notes = [ref["inprompt"] for ref in refs if ref.get("inprompt")]
    parts = [system_prompt, user_prompt]
    if image_notes:
        parts.append("\n".join(f"Reference note: {note}" for note in image_notes))
    return "\n".join(part for part in parts if part).strip() or "Generate a high quality game asset."


class Node(BaseNode):
    async def run(self, context: RuntimeContext):
        ratio = str(context.params.get("ratio") or context.params.get("aspect_ratio") or "1:1")
        resolution = str(context.params.get("resolution", "2K"))
        width, height, size = image_size_from_resolution(resolution, ratio)
        model = str(context.params.get("model") or DEFAULT_MODEL).strip() or DEFAULT_MODEL
        refs = collect_reference_images(context)
        prompt = _build_prompt(context, refs)

        payload = {
            "model": model,
            "prompt": prompt,
            "size": size,
        }
        if refs:
            payload["image"] = [ref["data_uri"] for ref in refs]
            payload["extra_body"] = {"response_format": "b64_json"}
        else:
            payload["return_base64"] = True

        api_key = _agnes_api_key()
        response = await asyncio.to_thread(_post_agnes_json, payload, api_key)
        image = decode_image_response(response, provider_name="Agnes AI API")

        output = Path(context.output_dir) / f"{context.node_id}_agnes_ai.png"
        output.write_bytes(image)

        return {
            "image": {
                "type": "image",
                "path": str(output),
                "url": f"/outputs/{context.job_id}/{output.name}",
                "width": width,
                "height": height,
                "mime": "image/png",
                "system_prompt": context.input_or_param("system_prompt"),
                "prompt": prompt,
                "reference_images_count": len(refs),
                "api_mode": "edit" if refs else "generate",
                "api_endpoint": f"{BASE_URL}{ENDPOINT}",
                "model": model,
            }
        }
