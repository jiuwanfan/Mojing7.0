from collections import defaultdict, deque

PORT_TYPES = {"text", "image", "video", "json", "number", "boolean", "image[]", "video[]"}
SKIPPABLE_INPUT_TYPES = {"text_input", "image_input"}


class WorkflowCompiler:
    def __init__(self, registry):
        self.registry = registry

    def compile(self, workflow: dict) -> dict:
        errors: list[dict] = []
        nodes = workflow.get("nodes", [])
        by_id = {node["id"]: node for node in nodes}
        skipped_input_ids = {
            node["id"]
            for node in nodes
            if node.get("type") in SKIPPABLE_INPUT_TYPES and node.get("data", {}).get("skipped")
        }
        edges = [edge for edge in workflow.get("edges", []) if edge.get("source") not in skipped_input_ids]

        for node in nodes:
            node_type = node.get("type")
            if node_type not in self.registry.schema_by_id:
                errors.append({"node_id": node.get("id"), "message": f"Unknown node type: {node_type}"})

        for edge in edges:
            source = by_id.get(edge.get("source"))
            target = by_id.get(edge.get("target"))
            if not source or not target:
                errors.append({"edge_id": edge.get("id"), "message": "Edge references missing node"})
                continue
            source_port = self._port(source.get("type"), "outputs", edge.get("sourceHandle"))
            target_port = self._port(target.get("type"), "inputs", edge.get("targetHandle"))
            if not source_port or not target_port:
                errors.append({"edge_id": edge.get("id"), "message": "Edge references missing port"})
                continue
            if source_port["type"] != target_port["type"]:
                errors.append(
                    {
                        "edge_id": edge.get("id"),
                        "message": f"Type mismatch: {source_port['type']} -> {target_port['type']}",
                    }
                )

        incoming_by_input: dict[tuple[str, str], list[dict]] = defaultdict(list)
        for edge in edges:
            target_id = edge.get("target")
            target_handle = edge.get("targetHandle")
            target = by_id.get(target_id)
            if not target or not target_handle:
                continue
            target_port = self._port(target.get("type"), "inputs", target_handle)
            if target_port:
                incoming_by_input[(target_id, target_handle)].append(edge)

        for (target_id, target_handle), incoming_edges in incoming_by_input.items():
            target = by_id.get(target_id)
            target_port = self._port(target.get("type"), "inputs", target_handle) if target else None
            if not target_port or target_port["type"].endswith("[]") or len(incoming_edges) <= 1:
                continue
            errors.append(
                {
                    "edge_id": incoming_edges[-1].get("id"),
                    "message": f"Input {target_id}.{target_handle} accepts only one connection",
                }
            )

        order = self._topological_order(nodes, edges, errors)
        return {"errors": errors, "execution_order": order}

    def _port(self, node_type: str, group: str, name: str):
        schema = self.registry.schema_by_id.get(node_type)
        if not schema:
            return None
        return next((port for port in schema.get(group, []) if port["name"] == name), None)

    def _topological_order(self, nodes: list[dict], edges: list[dict], errors: list[dict]) -> list[str]:
        ids = [node["id"] for node in nodes]
        indegree = {node_id: 0 for node_id in ids}
        graph = defaultdict(list)
        for edge in edges:
            source = edge.get("source")
            target = edge.get("target")
            if source in indegree and target in indegree:
                graph[source].append(target)
                indegree[target] += 1

        queue = deque([node_id for node_id, count in indegree.items() if count == 0])
        order = []
        while queue:
            node_id = queue.popleft()
            order.append(node_id)
            for child in graph[node_id]:
                indegree[child] -= 1
                if indegree[child] == 0:
                    queue.append(child)

        if len(order) != len(ids):
            errors.append({"message": "Workflow graph contains a cycle"})
        return order
