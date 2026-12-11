from pathlib import Path
from typing import Any, Dict, List
from sqlalchemy import MetaData, Table, create_engine, func, inspect, select
from sqlalchemy.engine import Connection, Engine
from src.profiler import DataProfiler
from .base import BaseConnector


class DatabaseConnector(BaseConnector):
    def __init__(self, source_id: str, source_type: str, config: Dict[str, Any]):
        super().__init__(source_id, source_type, config)
        self.engine: Engine | None = None
        self.connection: Connection | None = None
        self.metadata = MetaData()

    def _build_connection_url(self) -> str:
        if "url" in self.config:
            return self.config["url"]

        if self.source_type == "sqlite":
            db_path = Path(self.config["path"])
            if not db_path.exists():
                raise FileNotFoundError(f"Файл базы данных SQLite не найден: {db_path}")
            return f"sqlite:///{db_path.resolve()}"

        if self.source_type in ("postgres", "postgresql"):
            user = self.config.get("user", "postgres")
            password = self.config.get("password", "")
            host = self.config.get("host", "localhost")
            port = self.config.get("port", 5432)
            dbname = self.config["database"]
            return f"postgresql+psycopg2://{user}:{password}@{host}:{port}/{dbname}"

        raise ValueError(f"Неподдерживаемый тип БД: {self.source_type}")

    def connect(self) -> None:
        url = self._build_connection_url()
        self.engine = create_engine(url)
        self.connection = self.engine.connect()

    def close(self) -> None:
        if self.connection is not None:
            self.connection.close()
            self.connection = None
        if self.engine is not None:
            self.engine.dispose()
            self.engine = None

    def get_tables(self) -> List[str]:
        if self.engine is None:
            raise RuntimeError("Соединение с БД не установлено. Вызовите connect().")
        inspector = inspect(self.engine)
        return inspector.get_table_names()

    def get_schema(self, table_name: str) -> List[Dict[str, str]]:
        if self.engine is None:
            raise RuntimeError("Соединение с БД не установлено. Вызовите connect().")
        inspector = inspect(self.engine)
        columns = inspector.get_columns(table_name)
        return [
            {"name": col["name"], "type": str(col["type"])}
            for col in columns
        ]

    def get_row_count(self, table_name: str) -> int:
        if self.engine is None or self.connection is None:
            raise RuntimeError("Соединение с БД не установлено. Вызовите connect().")
        table = Table(table_name, self.metadata, autoload_with=self.engine)
        query = select(func.count()).select_from(table)
        result = self.connection.execute(query).scalar()
        return int(result or 0)

    def get_sample(self, table_name: str, limit: int = 5) -> List[Dict[str, Any]]:
        if self.engine is None or self.connection is None:
            raise RuntimeError("Соединение с БД не установлено. Вызовите connect().")
        table = Table(table_name, self.metadata, autoload_with=self.engine)
        query = select(table).limit(limit)
        rows = self.connection.execute(query).mappings().all()

        clean_rows: List[Dict[str, Any]] = []
        for row in rows:
            clean_row: Dict[str, Any] = {}
            for key, value in dict(row).items():
                if value is not None and not isinstance(value, (int, float, str, bool)):
                    clean_row[key] = str(value)
                else:
                    clean_row[key] = value
            clean_rows.append(clean_row)
        return clean_rows

    def get_column_stats(self, table_name: str, column_name: str, column_type: str) -> Dict[str, Any]:
        if self.connection is None:
            raise RuntimeError("Соединение с БД не установлено. Вызовите connect().")
        upper_type = column_type.upper()
        is_num_or_date = any(
            kw in upper_type for kw in ("INT", "NUMERIC", "DECIMAL", "FLOAT", "REAL", "DOUBLE", "DATE", "TIME")
        )
        return DataProfiler.profile_sql_column(
            conn=self.connection,
            table_name=table_name,
            column_name=column_name,
            is_numeric_or_date=is_num_or_date,
        )
