from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass
class RuntimeContext:
    job_id: str
    node_id: str
    variables: dict[str, Any]
    inputs: dict[str, Any]
    params: dict[str, Any]
    output_dir: Path

    def input_or_param(self, input_name: str, param_name: str | None = None, default: Any = "") -> Any:
        value = self.inputs.get(input_name)
        if value is not None and value != "":
            return value
        return self.params.get(param_name or input_name, default)


class BaseNode:
    async def run(self, context: RuntimeContext) -> dict[str, Any]:
        raise NotImplementedError
