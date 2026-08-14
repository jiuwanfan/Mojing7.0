from runtime.base import BaseNode, RuntimeContext


class Node(BaseNode):
    async def run(self, context: RuntimeContext):
        return {"text": context.params.get("text", "")}
