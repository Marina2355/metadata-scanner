import json
from typing import List, Dict, Any, Optional
from dataclasses import dataclass, asdict


@dataclass
class SearchableDocument:
    """Единый формат объекта для поиска."""
    doc_id: str              # Уникальный ID: "source::table" или "source::table::column"
    source: str
    table: str
    column: Optional[str]    # None если это документ таблицы
    text: str                # Текстовое представление для поиска
    level: str               # "table" или "column"


class CatalogAdapter:
    """Адаптер: загружает catalog.json и превращает его в документы для поиска."""

    def __init__(self, catalog_path: str):
        self.catalog_path = catalog_path
        self.documents: List[SearchableDocument] = []
        self._raw_catalog: Dict[str, Any] = {}

    def load(self) -> None:
        """Загружает каталог из JSON."""
        with open(self.catalog_path, "r", encoding="utf-8") as f:
            self._raw_catalog = json.load(f)

    def _safe_str(self, value: Any) -> str:
        """Безопасно превращает значение в строку. Обрабатывает None и пустые значения."""
        if value is None:
            return ""
        if isinstance(value, str):
            return value.strip()
        return str(value).strip()

    def _build_table_text(self, source: str, table_name: str,
                          description: str, columns: List[Dict]) -> str:
        """Строит текстовое представление таблицы."""
        parts = [source, table_name]
        if description:
            parts.append(description)
        # Добавляем имена колонок — они важны для поиска
        col_names = [self._safe_str(c.get("name")) for c in columns if c.get("name")]
        if col_names:
            parts.append("columns: " + ", ".join(col_names))
        return " | ".join(p for p in parts if p)

    def _build_column_text(self, source: str, table_name: str,
                           column: Dict) -> str:
        """Строит текстовое представление колонки."""
        parts = [
            source,
            table_name,
            self._safe_str(column.get("name")),
            self._safe_str(column.get("type")),
            self._safe_str(column.get("description"))
        ]
        return " | ".join(p for p in parts if p)

    def build_documents(self) -> List[SearchableDocument]:
        """Преобразует каталог в список документов для поиска."""
        self.documents = []
        sources = self._raw_catalog.get("sources", [])

        for source in sources:
            source_name = self._safe_str(source.get("name"))
            if not source_name:
                continue  # пропускаем источник без имени

            for table in source.get("tables", []):
                table_name = self._safe_str(table.get("name"))
                if not table_name:
                    continue  # пропускаем таблицу без имени

                description = self._safe_str(table.get("description"))
                columns = table.get("columns", []) or []

                # Документ уровня таблицы
                table_doc = SearchableDocument(
                    doc_id=f"{source_name}::{table_name}",
                    source=source_name,
                    table=table_name,
                    column=None,
                    text=self._build_table_text(source_name, table_name, description, columns),
                    level="table"
                )
                self.documents.append(table_doc)

                # Документы уровня колонок
                for col in columns:
                    col_name = self._safe_str(col.get("name"))
                    if not col_name:
                        continue  # пропускаем колонку без имени
                    col_doc = SearchableDocument(
                        doc_id=f"{source_name}::{table_name}::{col_name}",
                        source=source_name,
                        table=table_name,
                        column=col_name,
                        text=self._build_column_text(source_name, table_name, col),
                        level="column"
                    )
                    self.documents.append(col_doc)

        return self.documents

    def get_document_by_id(self, doc_id: str) -> Optional[SearchableDocument]:
        """Позволяет поисковому модулю получить метаданные по ID."""
        for doc in self.documents:
            if doc.doc_id == doc_id:
                return doc
        return None

    def to_dicts(self) -> List[Dict[str, Any]]:
        """Удобный формат для передачи в поисковый модуль."""
        return [asdict(d) for d in self.documents]