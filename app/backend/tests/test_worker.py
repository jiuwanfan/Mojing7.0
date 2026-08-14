import asyncio
import tempfile
import unittest
from pathlib import Path

from runtime.base import BaseNode
from runtime.worker import Worker, render_safe_template


class TextInputNode(BaseNode):
    async def run(self, context):
        return {"text": context.params.get("text", "")}


class EchoNode(BaseNode):
    async def run(self, context):
        return {"text": context.input_or_param("prompt", default="fallback")}


class Registry:
    schema_by_id = {
        "text_input": {
            "inputs": [],
            "outputs": [{"name": "text", "type": "text"}],
        },
        "echo": {
            "inputs": [{"name": "prompt", "type": "text"}],
            "outputs": [{"name": "text", "type": "text"}],
        },
    }
    node_classes = {"text_input": TextInputNode, "echo": EchoNode}


class Queue:
    async def is_cancelled(self, job_id):
        return False


class Events:
    def __init__(self):
        self.items = []

    async def publish(self, event):
        self.items.append(event)


class WorkerTests(unittest.TestCase):
    def test_safe_template_allows_only_bounded_variable_lookups(self):
        rendered = render_safe_template("项目：{{ project.name }} / {{ count }}", {"project": {"name": "墨境"}, "count": 2})
        self.assertEqual(rendered, "项目：墨境 / 2")

    def test_safe_template_rejects_expressions_and_private_attributes(self):
        with self.assertRaisesRegex(ValueError, "Unsupported"):
            render_safe_template("{{ cycler.__init__.__globals__ }}", {})
        with self.assertRaisesRegex(ValueError, "Unsupported"):
            render_safe_template("{{ count + 1 }}", {"count": 1})

    def test_skipped_input_does_not_block_downstream_node(self):
        async def run():
            events = Events()
            workflow = {
                "name": "skip input",
                "nodes": [
                    {
                        "id": "text_1",
                        "type": "text_input",
                        "data": {"params": {"text": "hidden"}, "skipped": True},
                    },
                    {
                        "id": "echo_1",
                        "type": "echo",
                        "data": {"params": {"prompt": "local prompt"}},
                    },
                ],
                "edges": [
                    {
                        "id": "edge_text_echo",
                        "source": "text_1",
                        "target": "echo_1",
                        "sourceHandle": "text",
                        "targetHandle": "prompt",
                    }
                ],
                "variables": {},
            }
            with tempfile.TemporaryDirectory() as temp_dir:
                worker = Worker(Queue(), Registry(), events, Path(temp_dir))
                result = await worker.execute("job_skip", workflow)

            self.assertEqual(result["status"], "success")
            self.assertEqual(result["failed_nodes"], [])
            self.assertEqual(result["outputs"]["echo_1"]["text"], "local prompt")
            self.assertTrue(any(event["event"] == "node_skipped" and event["node_id"] == "text_1" for event in events.items))
            self.assertTrue(any(event["event"] == "node_finished" and event["node_id"] == "echo_1" for event in events.items))

        asyncio.run(run())


if __name__ == "__main__":
    unittest.main()
