import asyncio

from runtime.base import BaseNode, RuntimeContext
from runtime.openai_api import chat_completion, model_value


class Node(BaseNode):
    async def run(self, context: RuntimeContext):
        prompt = context.input_or_param("prompt")
        system = context.params.get("system_prompt", "You are a senior game art prompt engineer.")
        model = str(context.params.get("model") or model_value("gemini"))
        temperature = float(context.params.get("temperature") or 0.7)
        max_tokens = int(context.params.get("max_tokens") or 2048)
        text = await asyncio.to_thread(
            chat_completion,
            [
                {"role": "system", "content": str(system)},
                {"role": "user", "content": str(prompt)},
            ],
            model=model,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        return {
            "text": text
        }
