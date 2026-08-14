import asyncio
import json
import os
from pathlib import Path
import re
from typing import Any

from runtime.base import RuntimeContext
from runtime.compiler import WorkflowCompiler
from runtime.openai_api import redact_sensitive

SKIPPABLE_INPUT_TYPES = {"text_input", "image_input"}
SAFE_VARIABLE_PATTERN = re.compile(r"{{\s*([A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*){0,2})\s*}}")


def render_safe_template(value: str, variables: dict[str, Any]) -> str:
    matches = list(SAFE_VARIABLE_PATTERN.finditer(value))
    stripped = SAFE_VARIABLE_PATTERN.sub("", value)
    if "{{" in stripped or "}}" in stripped:
        raise ValueError("Unsupported workflow variable expression")

    def replace(match: re.Match[str]) -> str:
        current: Any = variables
        path = match.group(1).split(".")
        if any(part.startswith("_") for part in path):
            raise ValueError("Unsupported workflow variable expression")
        for part in path:
            if not isinstance(current, dict) or part not in current:
                return match.group(0)
            current = current[part]
        if current is None:
            return ""
        if isinstance(current, (dict, list)):
            return json.dumps(current, ensure_ascii=False)
        return str(current)

    if not matches:
        return value
    return SAFE_VARIABLE_PATTERN.sub(replace, value)


class Worker:
    def __init__(self, queue, registry, events, output_dir: Path):
        self.queue = queue
        self.registry = registry
        self.events = events
        self.output_dir = output_dir
        self.task: asyncio.Task | None = None
        self.running = False
        self.node_timeout_seconds = int(os.getenv("MOJING_NODE_TIMEOUT_SECONDS", "240") or "240")

    async def start(self) -> None:
        self.running = True
        self.task = asyncio.create_task(self._loop())

    async def stop(self) -> None:
        self.running = False
        if self.task:
            self.task.cancel()

    async def _loop(self) -> None:
        while self.running:
            claimed = await self.queue.claim_next()
            if not claimed:
                await asyncio.sleep(0.5)
                continue
            job_id, workflow = claimed
            try:
                result = await self.execute(job_id, workflow)
                status = result.get("status") or ("failed" if result.get("failed_nodes") else "success")
                await self.queue.finish(job_id, result, status=status)
            except Exception as exc:
                error_message = redact_sensitive(str(exc))
                await self.queue.fail(job_id, error_message)
                await self.events.publish({"event": "workflow_failed", "job_id": job_id, "error": error_message})

    async def execute(self, job_id: str, workflow: dict) -> dict[str, Any]:
        compiler = WorkflowCompiler(self.registry)
        nodes = {node["id"]: node for node in workflow["nodes"]}
        skipped_input_ids = {
            node_id
            for node_id, node in nodes.items()
            if node.get("type") in SKIPPABLE_INPUT_TYPES and node.get("data", {}).get("skipped")
        }
        effective_edges = [edge for edge in workflow.get("edges", []) if edge.get("source") not in skipped_input_ids]
        effective_workflow = {**workflow, "edges": effective_edges}
        compiled = compiler.compile(effective_workflow)
        if compiled["errors"]:
            raise ValueError(compiled["errors"])

        job_dir = self.output_dir / job_id
        job_dir.mkdir(parents=True, exist_ok=True)
        node_outputs: dict[str, dict[str, Any]] = {}
        failed_nodes: set[str] = set()
        node_errors: dict[str, str] = {}
        edges = effective_edges

        await self.events.publish({"event": "workflow_started", "job_id": job_id})
        for node_id in compiled["execution_order"]:
            if await self.queue.is_cancelled(job_id):
                result = {
                    "outputs": node_outputs,
                    "failed_nodes": sorted(failed_nodes),
                    "node_errors": node_errors,
                    "status": "cancelled",
                }
                await self.events.publish({"event": "workflow_cancelled", "job_id": job_id, "result": result})
                return result

            node = nodes[node_id]
            if node_id in skipped_input_ids:
                await self.events.publish({"event": "node_skipped", "job_id": job_id, "node_id": node_id})
                continue

            dependencies = [edge["source"] for edge in edges if edge["target"] == node_id]
            if any(dep in failed_nodes for dep in dependencies):
                failed_nodes.add(node_id)
                node_errors[node_id] = "Skipped because an upstream node failed."
                await self.events.publish({"event": "node_skipped", "job_id": job_id, "node_id": node_id})
                continue

            inputs = self._collect_inputs(node_id, nodes[node_id]["type"], edges, node_outputs)
            params = self._render_params(node.get("data", {}).get("params", {}), workflow.get("variables", {}))
            node_class = self.registry.node_classes[node["type"]]
            instance = node_class()
            await self.events.publish({"event": "node_started", "job_id": job_id, "node_id": node_id})
            try:
                context = RuntimeContext(
                    job_id=job_id,
                    node_id=node_id,
                    variables=workflow.get("variables", {}),
                    inputs=inputs,
                    params=params,
                    output_dir=job_dir,
                )
                if self.node_timeout_seconds > 0:
                    output = await asyncio.wait_for(instance.run(context), timeout=self.node_timeout_seconds)
                else:
                    output = await instance.run(context)
                node_outputs[node_id] = output
                await self.events.publish(
                    {"event": "node_finished", "job_id": job_id, "node_id": node_id, "output": output}
                )
            except Exception as exc:
                failed_nodes.add(node_id)
                error_message = str(exc) or (
                    f"Node timed out after {self.node_timeout_seconds} seconds"
                    if isinstance(exc, asyncio.TimeoutError)
                    else exc.__class__.__name__
                )
                error_message = redact_sensitive(error_message)
                node_errors[node_id] = error_message
                await self.events.publish(
                    {"event": "node_failed", "job_id": job_id, "node_id": node_id, "error": error_message}
                )

        if await self.queue.is_cancelled(job_id):
            result = {
                "outputs": node_outputs,
                "failed_nodes": sorted(failed_nodes),
                "node_errors": node_errors,
                "status": "cancelled",
            }
            await self.events.publish({"event": "workflow_cancelled", "job_id": job_id, "result": result})
            return result

        status = "failed" if failed_nodes else "success"
        result = {
            "outputs": node_outputs,
            "failed_nodes": sorted(failed_nodes),
            "node_errors": node_errors,
            "status": status,
        }
        await self.events.publish({"event": "workflow_finished", "job_id": job_id, "status": status, "result": result})
        return result

    def _collect_inputs(
        self,
        node_id: str,
        node_type: str,
        edges: list[dict],
        node_outputs: dict[str, dict],
    ) -> dict[str, Any]:
        inputs = {}
        for edge in edges:
            if edge["target"] != node_id:
                continue
            target_port = self._port(node_type, "inputs", edge["targetHandle"])
            if not target_port:
                continue
            source_output = node_outputs.get(edge["source"], {})
            value = source_output.get(edge["sourceHandle"])
            if value is None or value == "":
                continue
            if target_port["type"].endswith("[]"):
                inputs.setdefault(edge["targetHandle"], []).append(value)
            else:
                inputs[edge["targetHandle"]] = value
        return inputs

    def _port(self, node_type: str, group: str, name: str) -> dict[str, Any] | None:
        schema = self.registry.schema_by_id.get(node_type)
        if not schema:
            return None
        return next((port for port in schema.get(group, []) if port["name"] == name), None)

    def _render_params(self, params: dict[str, Any], variables: dict[str, Any]) -> dict[str, Any]:
        rendered = {}
        for key, value in params.items():
            if isinstance(value, str):
                rendered[key] = render_safe_template(value, variables)
            else:
                rendered[key] = value
        return rendered
