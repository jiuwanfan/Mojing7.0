import importlib.util
import json
from pathlib import Path

from runtime.compiler import PORT_TYPES


FIELD_TYPES = {"text", "textarea", "number", "select"}


class PluginRegistry:
    def __init__(self, plugin_dir: Path):
        self.plugin_dir = plugin_dir
        self.schemas: list[dict] = []
        self.schema_by_id: dict[str, dict] = {}
        self.node_classes: dict[str, type] = {}
        self.load_errors: list[dict] = []

    def load(self, *, continue_on_error: bool = False) -> None:
        self.plugin_dir.mkdir(parents=True, exist_ok=True)
        for plugin in self.plugin_dir.iterdir():
            if not plugin.is_dir():
                continue
            schema_path = plugin / "schema.json"
            module_path = plugin / "plugin.py"
            if not schema_path.exists() or not module_path.exists():
                continue

            try:
                schema = json.loads(schema_path.read_text(encoding="utf-8"))
                self._validate_schema(schema, plugin.name)
                module_name = f"workflow_plugin_{plugin.name}"
                spec = importlib.util.spec_from_file_location(module_name, module_path)
                if not spec or not spec.loader:
                    raise RuntimeError("Could not create plugin import spec")
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
                node_class = getattr(module, "Node")

                self.schemas.append(schema)
                self.schema_by_id[schema["id"]] = schema
                self.node_classes[schema["id"]] = node_class
            except Exception as exc:
                self.load_errors.append({"plugin": plugin.name, "error": str(exc)})
                if not continue_on_error:
                    raise

    def _validate_schema(self, schema: dict, plugin_name: str) -> None:
        prefix = f"Plugin {plugin_name}"
        for key in ("id", "name", "category", "inputs", "outputs", "fields"):
            if key not in schema:
                raise ValueError(f"{prefix} schema missing required key: {key}")
        if not isinstance(schema["id"], str) or not schema["id"].strip():
            raise ValueError(f"{prefix} schema id must be a non-empty string")
        if schema["id"] in self.schema_by_id:
            raise ValueError(f"{prefix} duplicates schema id: {schema['id']}")

        for group in ("inputs", "outputs"):
            ports = schema[group]
            if not isinstance(ports, list):
                raise ValueError(f"{prefix} schema {group} must be a list")
            seen_names: set[str] = set()
            for port in ports:
                name = port.get("name") if isinstance(port, dict) else None
                port_type = port.get("type") if isinstance(port, dict) else None
                if not name or not isinstance(name, str):
                    raise ValueError(f"{prefix} {group} contains a port without a valid name")
                if name in seen_names:
                    raise ValueError(f"{prefix} {group} contains duplicate port: {name}")
                if port_type not in PORT_TYPES:
                    raise ValueError(f"{prefix} {group}.{name} uses unsupported type: {port_type}")
                seen_names.add(name)

        for field in schema["fields"]:
            key = field.get("key") if isinstance(field, dict) else None
            field_type = field.get("type") if isinstance(field, dict) else None
            if not key or not isinstance(key, str):
                raise ValueError(f"{prefix} contains a field without a valid key")
            if field_type not in FIELD_TYPES:
                raise ValueError(f"{prefix} field {key} uses unsupported type: {field_type}")
            if field_type == "select" and not field.get("options"):
                raise ValueError(f"{prefix} select field {key} must define options")
