import unittest

from runtime.compiler import WorkflowCompiler


class Registry:
    schema_by_id = {
        "text_input": {
            "inputs": [],
            "outputs": [{"name": "text", "type": "text"}],
        },
        "gemini_text": {
            "inputs": [{"name": "prompt", "type": "text"}],
            "outputs": [{"name": "text", "type": "text"}],
        },
        "image_input": {
            "inputs": [],
            "outputs": [{"name": "image", "type": "image"}],
        },
    }


class CompilerTests(unittest.TestCase):
    def test_compiler_rejects_type_mismatch(self):
        workflow = {
            "nodes": [
                {"id": "img", "type": "image_input"},
                {"id": "text", "type": "gemini_text"},
            ],
            "edges": [
                {
                    "id": "edge_1",
                    "source": "img",
                    "target": "text",
                    "sourceHandle": "image",
                    "targetHandle": "prompt",
                }
            ],
        }

        result = WorkflowCompiler(Registry()).compile(workflow)

        self.assertTrue(result["errors"])
        self.assertIn("Type mismatch", result["errors"][0]["message"])

    def test_compiler_ignores_edges_from_skipped_input_nodes(self):
        workflow = {
            "nodes": [
                {"id": "img", "type": "image_input", "data": {"skipped": True}},
                {"id": "text", "type": "gemini_text"},
            ],
            "edges": [
                {
                    "id": "edge_1",
                    "source": "img",
                    "target": "text",
                    "sourceHandle": "image",
                    "targetHandle": "prompt",
                }
            ],
        }

        result = WorkflowCompiler(Registry()).compile(workflow)

        self.assertEqual(result["errors"], [])

    def test_compiler_rejects_cycles(self):
        workflow = {
            "nodes": [
                {"id": "a", "type": "gemini_text"},
                {"id": "b", "type": "gemini_text"},
            ],
            "edges": [
                {"id": "ab", "source": "a", "target": "b", "sourceHandle": "text", "targetHandle": "prompt"},
                {"id": "ba", "source": "b", "target": "a", "sourceHandle": "text", "targetHandle": "prompt"},
            ],
        }

        result = WorkflowCompiler(Registry()).compile(workflow)

        self.assertTrue(any("cycle" in error["message"] for error in result["errors"]))


if __name__ == "__main__":
    unittest.main()
