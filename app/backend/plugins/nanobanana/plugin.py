import asyncio
import json as _json
from pathlib import Path

from runtime.base import BaseNode, RuntimeContext
from runtime.image_utils import collect_reference_images, decode_image_response, image_size_from_resolution
from runtime.openai_api import env_value, model_value, post_json


def _env(name: str, default: str = "") -> str:
    return (env_value(name) or default).strip()


def _model_name(ui_model: str) -> str:
    model = str(ui_model or "").strip()
    normalized = model.lower().replace("-", " ").replace("_", " ")
    if normalized in {"nanobanana pro", "nano banana pro", "pro"}:
        return _env("NANOBANANA_PRO_MODEL", model_value("nanobanana_pro"))
    if normalized in {"nanobanana2", "nanobanana 2", "nano banana2", "nano banana 2"}:
        return _env("NANOBANANA_MODEL", model_value("nanobanana"))
    return model or _env("NANOBANANA_MODEL", model_value("nanobanana"))


def _analyze_reference_images(refs: list[dict], model: str) -> str:
    """Use a vision model to analyze reference images and produce an image-generation prompt."""
    if not refs:
        return ""

    vision_model = _env("NANOBANANA_VISION_MODEL", model_value("vision"))
    parts = []
    for i, ref in enumerate(refs):
        parts.append({
            "type": "image_url",
            "image_url": {"url": ref["data_uri"], "detail": "high"}
        })
    parts.append({
        "type": "text",
        "text": (
            "Describe this image as an AI image generation prompt. Output at least 150 words. "
            "Cover: main subject (who/what, pose, expression, clothing, accessories), "
            "art style (photorealistic/anime/pixel art/3D render/etc), "
            "dominant colors (name specific hex or color names), "
            "composition (camera angle, framing, distance), "
            "lighting (direction, intensity, color temperature), "
            "mood/atmosphere, "
            "background details, "
            "and any unique distinctive elements. "
            "Format as a single flowing paragraph. Output the prompt ONLY."
        )
    })

    response = post_json(
        "/chat/completions",
        {
            "model": vision_model,
            "messages": [{"role": "user", "content": parts}],
            "max_tokens": 1024,
            "temperature": 0.3,
        },
        api_key_names=("NANOBANANA_API_KEY", "OPENAI_API_KEY"),
        api_base_names=("NANOBANANA_BASE_URL", "OPENAI_BASE_URL"),
        default_base="https://api.openai.com/v1",
    )

    choices = response.get("choices", [])
    if choices:
        content = choices[0].get("message", {}).get("content", "")
        if isinstance(content, str):
            return content.strip()
    return ""


def _build_prompt(context: RuntimeContext, refs: list[dict], image_model: str) -> str:
    """Build the final prompt. Reference analysis is the main content, user instruction is the modifier."""
    user_prompt = context.input_or_param("user_prompt", "prompt")
    reference_instruction = (
        "Use the reference image analysis as the primary visual source. "
        "Keep the subject identity, pose, composition, lighting, color palette, style, and distinctive details close to the reference unless the user explicitly asks to change them."
    )

    # Collect image in-prompt notes
    inprompts = [ref["inprompt"] for ref in refs if ref["inprompt"]]
    notes = " ".join(inprompts)

    # Vision analysis of references
    vision_analysis = ""
    if refs:
        try:
            vision_analysis = _analyze_reference_images(refs, image_model)
        except Exception:
            vision_analysis = ""

    if vision_analysis:
        # Reference analysis is the base, user instruction refines it
        if user_prompt:
            prompt = f"{reference_instruction}\n\n{vision_analysis}\n\nModify according to this instruction: {user_prompt}"
        else:
            prompt = f"{reference_instruction}\n\n{vision_analysis}"
        if notes:
            prompt = f"{prompt}\n\nAdditional notes: {notes}"
    else:
        system_prompt = context.input_or_param("system_prompt")
        parts = [p for p in [system_prompt, user_prompt, notes] if p]
        prompt = "\n".join(parts)

    return prompt.strip() or "Generate a high quality game asset."


class Node(BaseNode):
    async def run(self, context: RuntimeContext):
        ui_model = context.params.get("model") or model_value("nanobanana")
        ratio = str(context.params.get("ratio") or context.params.get("aspect_ratio") or "1:1")
        resolution = str(context.params.get("resolution", "2K"))

        # Calculate size from resolution × aspect_ratio (takes priority over explicit size)
        w, h, size = image_size_from_resolution(resolution, ratio)
        model = _model_name(ui_model)

        refs = collect_reference_images(context)
        has_reference = len(refs) > 0

        prompt = await asyncio.to_thread(_build_prompt, context, refs, model)

        endpoint = _env("NANOBANANA_IMAGE_ENDPOINT", model_value("image_endpoint"))
        if _env("MOJING_DEBUG_API").lower() in {"1", "true", "yes", "on"}:
            debug_log = {
                "node_id": context.node_id,
                "has_reference": has_reference,
                "reference_count": len(refs),
                "input_keys": list(context.inputs.keys()),
                "prompt": prompt,
                "model": model,
                "endpoint": endpoint,
            }
            debug_path = Path(context.output_dir) / f"_debug_{context.node_id}.json"
            debug_path.parent.mkdir(parents=True, exist_ok=True)
            debug_path.write_text(_json.dumps(debug_log, indent=2, ensure_ascii=False, default=str), encoding="utf-8")

        payload = {
            "model": model,
            "prompt": prompt,
            "size": size,
            "n": 1,
        }

        response = await asyncio.to_thread(
            post_json,
            endpoint,
            payload,
            api_key_names=("NANOBANANA_API_KEY", "OPENAI_API_KEY"),
            api_base_names=("NANOBANANA_BASE_URL", "OPENAI_BASE_URL"),
            default_base="https://api.openai.com/v1",
        )
        image = decode_image_response(response, provider_name="NanoBanana API")

        output = Path(context.output_dir) / f"{context.node_id}_nanobanana.png"
        output.write_bytes(image)

        return {
            "image": {
                "type": "image",
                "path": str(output),
                "url": f"/outputs/{context.job_id}/{output.name}",
                "width": int(size.split("x")[0]),
                "height": int(size.split("x")[1]),
                "mime": "image/png",
                "system_prompt": context.input_or_param("system_prompt"),
                "prompt": prompt[:500],
                "reference_images_count": len(refs),
                "model": payload["model"],
            }
        }
