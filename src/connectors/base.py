from abc import ABC, abstractmethod
from typing import Any, Dict, List


class BaseConnector(ABC):
    def __init__(self, source_id: str, source_type: str, config: Dict[str, Any]):
        self.source_id = source_id
        self.source_type = source_type
        self.config = config

    @abstractmethod
    def connect(self) -> None:
        pass

    @abstractmethod
    def close(self) -> None:
        pass

    @abstractmethod
    def get_tables(self) -> List[str]:
        pass

    @abstractmethod
    def get_schema(self, table_name: str) -> List[Dict[str, str]]:
        pass

    @abstractmethod
    def get_row_count(self, table_name: str) -> int:
        pass

    @abstractmethod
    def get_sample(self, table_name: str, limit: int = 5) -> List[Dict[str, Any]]:
        pass

    def get_column_stats(self, table_name: str, column_name: str, column_type: str) -> Dict[str, Any]:
        return {}

    def extract_metadata(self, sample_limit: int = 5) -> Dict[str, Any]:
        tables_metadata = []
        for table_name in self.get_tables():
            columns_info = []
            for col in self.get_schema(table_name):
                col_entry: Dict[str, Any] = {
                    "name": col["name"],
                    "type": col["type"],
                }
                stats = self.get_column_stats(table_name, col["name"], col["type"])
                if stats:
                    col_entry["stats"] = stats
                columns_info.append(col_entry)

            tables_metadata.append({
                "name": table_name,
                "columns": columns_info,
                "row_count": self.get_row_count(table_name),
                "sample_data": self.get_sample(table_name, limit=sample_limit),
            })

        return {
            "source_id": self.source_id,
            "source_type": self.source_type,
            "tables": tables_metadata,
        }

    def __enter__(self):
        self.connect()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
