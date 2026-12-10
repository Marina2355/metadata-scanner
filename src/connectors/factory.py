from typing import Any, Dict
from .base import BaseConnector
from .database import DatabaseConnector
from .file import FileConnector


def create_connector(source_config: Dict[str, Any]) -> BaseConnector:
    if "id" not in source_config or "type" not in source_config:
        raise ValueError("Конфигурация источника должна содержать ключи 'id' и 'type'")

    source_id = source_config["id"]
    source_type = str(source_config["type"]).lower().strip()

    if source_type in ("sqlite", "postgres", "postgresql"):
        return DatabaseConnector(source_id=source_id, source_type=source_type, config=source_config)

    if source_type in ("csv", "parquet", "file", "folder"):
        return FileConnector(source_id=source_id, source_type=source_type, config=source_config)

    raise ValueError(f"Неподдерживаемый тип источника: '{source_type}'")
