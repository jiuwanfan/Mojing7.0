from runtime.base import BaseNode, RuntimeContext


class Node(BaseNode):
    async def run(self, context: RuntimeContext):
        path = context.params.get("path", "")
        if not path:
            return {}
        return {"image": {"type": "image", "path": path, "mime": "image/png"}}
