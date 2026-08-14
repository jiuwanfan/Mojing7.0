import asyncio
from pathlib import Path

from runtime.base import BaseNode, RuntimeContext
from runtime.image_utils import collect_reference_image_files, decode_image_response, gpt_image_size_from_resolution
from runtime.openai_api import env_value, model_value, post_json, post_multipart


def _env(name: str, default: str = "") -> str:
    return (env_value(name) or default).strip()


def _reference_prompt(prompt: str, image_prompts: list[str]) -> str:
    reference_instruction = (
        "Use the uploaded reference image(s) as strong visual references. "
        "Preserve the main subject, composition, style, color palette, pose, and distinctive details unless the user explicitly asks to change them."
    )
    parts = [reference_instruction, prompt]
    if image_prompts:
        parts.append("\n".join(f"Reference note: {text}" for text in image_prompts))
    return "\n".join(part for part in parts if part).strip()


class Node(BaseNode):
    async def run(self, context: RuntimeContext):
        system_prompt = context.input_or_param("system_prompt")
        prompt = context.input_or_param("user_prompt", "prompt")
        reference_files = collect_reference_image_files(context)
        image_prompts = [
            context.inputs.get(f"image{index}_inprompt")
            for index in range(1, 6)
            if context.inputs.get(f"image{index}_inprompt")
        ]
        full_prompt = "\n".join(
            part
            for part in [
                system_prompt,
                prompt,
                "\n".join(f"Reference note: {text}" for text in image_prompts),
            ]
            if part
        ).strip()
        if not full_prompt:
            full_prompt = "Generate a high quality game asset."

        model = context.params.get("model") or model_value("gpt_image")
        resolution = context.params.get("resolution", "2K")
        size = context.params.get("size") or gpt_image_size_from_resolution(resolution)
        if reference_files:
            edit_prompt = _reference_prompt(full_prompt, [str(text) for text in image_prompts])
            endpoint = _env("GPT_IMAGE_EDIT_ENDPOINT", model_value("gpt_image_edit_endpoint") or "/images/edits")
            file_field_name = "image" if len(reference_files) == 1 else "image[]"
            files = [
                {
                    "field_name": file_field_name,
                    "filename": item["filename"],
                    "content_type": item["mime"],
                    "content": item["content"],
                }
                for item in reference_files
            ]
            payload = {
                "model": model,
                "prompt": edit_prompt,
                "size": size,
                "n": 1,
            }
            try:
                response = await asyncio.to_thread(post_multipart, endpoint, payload, files)
            except Exception as exc:
                raise RuntimeError(
                    f"GPT Image reference-image endpoint failed at {endpoint}. "
                    "Check whether your provider supports image edits/reference images, or adjust the endpoint in API settings."
                ) from exc
            image = decode_image_response(response, provider_name="OpenAI image edit API")
            prompt_used = edit_prompt
            api_mode = "edit"
            api_endpoint = endpoint
        else:
            endpoint = "/images/generations"
            payload = {
                "model": model,
                "prompt": full_prompt,
                "size": size,
                "n": 1,
            }
            response = await asyncio.to_thread(post_json, endpoint, payload)
            image = decode_image_response(response, provider_name="OpenAI image API")
            prompt_used = full_prompt
            api_mode = "generate"
            api_endpoint = endpoint
        output = Path(context.output_dir) / f"{context.node_id}_gpt_image.png"
        output.write_bytes(image)
        return {
            "image": {
                "type": "image",
                "path": str(output),
                "url": f"/outputs/{context.job_id}/{output.name}",
                "width": int(size.split("x")[0]),
                "height": int(size.split("x")[1]),
                "mime": "image/png",
                "system_prompt": system_prompt,
                "prompt": prompt_used,
                "reference_images_count": len(reference_files),
                "reference_image_names": [item["filename"] for item in reference_files],
                "api_mode": api_mode,
                "api_endpoint": api_endpoint,
                "style": context.params.get("style", "game-icon"),
                "model": model,
            }
        }
