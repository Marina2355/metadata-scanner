import csv
from pathlib import Path
from typing import Any, Dict, List
import pandas as pd
import pyarrow.parquet as pq
from src.profiler import DataProfiler
from .base import BaseConnector


class FileConnector(BaseConnector):
    SUPPORTED_EXTENSIONS = {".csv", ".parquet"}

    def __init__(self, source_id: str, source_type: str, config: Dict[str, Any]):
        super().__init__(source_id, source_type, config)
        self.base_path = Path(self.config["path"])
        self._files_map: Dict[str, Path] = {}
        self._stats_cache: Dict[str, Dict[str, Dict[str, Any]]] = {}

    def connect(self) -> None:
        if not self.base_path.exists():
            raise FileNotFoundError(f"Файл или директория не найдены: {self.base_path}")

        if self.base_path.is_file():
            if self.base_path.suffix.lower() not in self.SUPPORTED_EXTENSIONS:
                raise ValueError(f"Неподдерживаемый формат файла: {self.base_path.suffix}")
            self._files_map = {self.base_path.stem: self.base_path}
        elif self.base_path.is_dir():
            self._files_map = {
                file_path.stem: file_path
                for file_path in sorted(self.base_path.iterdir())
                if file_path.is_file() and file_path.suffix.lower() in self.SUPPORTED_EXTENSIONS
            }
            if not self._files_map:
                raise ValueError(f"В папке {self.base_path} нет CSV или Parquet файлов")

    def close(self) -> None:
        self._files_map.clear()
        self._stats_cache.clear()

    def get_tables(self) -> List[str]:
        return list(self._files_map.keys())

    def get_schema(self, table_name: str) -> List[Dict[str, str]]:
        file_path = self._get_file_path(table_name)
        ext = file_path.suffix.lower()

        if ext == ".csv":
            df_preview = pd.read_csv(file_path, nrows=50)
            return [
                {"name": str(col), "type": str(dtype)}
                for col, dtype in df_preview.dtypes.items()
            ]

        if ext == ".parquet":
            schema = pq.read_schema(file_path)
            return [
                {"name": field.name, "type": str(field.type)}
                for field in schema
            ]

        raise ValueError(f"Неподдерживаемый формат файла: {ext}")

    def get_row_count(self, table_name: str) -> int:
        file_path = self._get_file_path(table_name)
        ext = file_path.suffix.lower()

        if ext == ".csv":
            with open(file_path, mode="r", encoding="utf-8", errors="replace", newline="") as f:
                reader = csv.reader(f)
                next(reader, None)
                return sum(1 for _ in reader)

        if ext == ".parquet":
            parquet_file = pq.ParquetFile(file_path)
            return int(parquet_file.metadata.num_rows)

        raise ValueError(f"Неподдерживаемый формат файла: {ext}")

    def get_sample(self, table_name: str, limit: int = 5) -> List[Dict[str, Any]]:
        file_path = self._get_file_path(table_name)
        ext = file_path.suffix.lower()

        if ext == ".csv":
            df_sample = pd.read_csv(file_path, nrows=limit)
        elif ext == ".parquet":
            parquet_file = pq.ParquetFile(file_path)
            first_batch = next(parquet_file.iter_batches(batch_size=limit), None)
            df_sample = first_batch.to_pandas() if first_batch is not None else pd.DataFrame()
        else:
            raise ValueError(f"Неподдерживаемый формат файла: {ext}")

        df_clean = df_sample.where(pd.notnull(df_sample), None)
        return df_clean.to_dict(orient="records")

    def get_column_stats(self, table_name: str, column_name: str, column_type: str) -> Dict[str, Any]:
        if table_name not in self._stats_cache:
            file_path = self._get_file_path(table_name)
            ext = file_path.suffix.lower()
            if ext == ".csv":
                df = pd.read_csv(file_path)
            elif ext == ".parquet":
                df = pd.read_parquet(file_path)
            else:
                return {}
            self._stats_cache[table_name] = DataProfiler.profile_dataframe(df)

        return self._stats_cache.get(table_name, {}).get(column_name, {})

    def _get_file_path(self, table_name: str) -> Path:
        if table_name not in self._files_map:
            raise KeyError(f"Таблица/файл '{table_name}' не найдены в источнике '{self.source_id}'")
        return self._files_map[table_name]
