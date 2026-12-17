import json
import logging
import sys
from pathlib import Path
from typing import Any, Dict, List

from src.connectors import create_connector
from src.search.enricher import build_searchable_text
from src.search.search_engine import HybridSearchEngine

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    stream=sys.stderr,
)
logger = logging.getLogger("metadata_scanner")


class MetadataScannerPipeline:
    def __init__(self, config_path: str = "config.json", catalog_path: str = "catalog.json"):
        self.config_path = Path(config_path)
        self.catalog_path = Path(catalog_path)
        self.engine: HybridSearchEngine | None = None

    def _load_config(self) -> List[Dict[str, Any]]:
        if not self.config_path.exists():
            logger.warning(f"Файл {self.config_path} не найден, использую источники по умолчанию.")
            return [
                {"id": "chinook_db", "type": "sqlite", "path": "./data/chinook.db"},
                {"id": "local_files", "type": "folder", "path": "./data"},
            ]

        raw_cfg = json.loads(self.config_path.read_text(encoding="utf-8"))
        if isinstance(raw_cfg, dict):
            return raw_cfg.get("sources", [])
        return raw_cfg

    def run_scan(self, sample_limit: int = 5) -> Dict[str, Any]:
        logger.info("=== ЭТАП 1: Сбор метаданных и профилирование (ТЗ №1) ===")
        sources_cfg = self._load_config()
        catalog: Dict[str, Any] = {"sources": []}

        for src in sources_cfg:
            src_id = src.get("id", "unknown")
            logger.info(f"Подключение к источнику: {src_id} ({src.get('type')})")
            try:
                with create_connector(src) as connector:
                    meta = connector.extract_metadata(sample_limit=sample_limit)
                    catalog["sources"].append(meta)
                    logger.info(f"Источник {src_id} обработан: таблиц — {len(meta.get('tables', []))}")
            except Exception as exc:
                logger.error(f"Ошибка при сканировании источника {src_id}: {exc}")

        self.catalog_path.write_text(
            json.dumps(catalog, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        logger.info(f"Каталог метаданных сохранён в {self.catalog_path}")
        return catalog

    def _prepare_search_documents(self, catalog: Dict[str, Any]) -> List[Dict[str, Any]]:
        sources = catalog.get("sources") or catalog.get("catalog") or []
        documents: List[Dict[str, Any]] = []

        for source in sources:
            if not isinstance(source, dict):
                continue
            source_name = source.get("source") or source.get("source_id", "unknown")

            for table in source.get("tables", []):
                table_name = table.get("name", "unknown")
                columns_list = []
                pii_tags = []

                for col in table.get("columns", []):
                    col_name = col.get("name", "")
                    columns_list.append(col_name)
                    stats = col.get("stats", {})
                    for tag in stats.get("pii_tags", []):
                        pii_tags.append(str(tag))
                    tag = stats.get("pii_type") or stats.get("detected_type") or col.get("pii_type")
                    if tag:
                        pii_tags.append(str(tag))

                enriched_description = build_searchable_text(source_name, table)
                documents.append({
                    "source": source_name,
                    "table": table_name,
                    "columns": columns_list,
                    "description": enriched_description,
                    "pii_tags": sorted(set(pii_tags)),
                })

        return documents

    def build_search_index(self, catalog: Dict[str, Any] | None = None) -> None:
        logger.info("=== ЭТАП 2: Инициализация умного гибридного поиска (ТЗ №2) ===")
        if catalog is None:
            if not self.catalog_path.exists():
                catalog = self.run_scan()
            else:
                catalog = json.loads(self.catalog_path.read_text(encoding="utf-8"))

        documents = self._prepare_search_documents(catalog)
        logger.info(f"Подготовлено таблиц для индексации: {len(documents)}")

        self.engine = HybridSearchEngine()
        self.engine.index_catalog(documents)
        logger.info("Индексы BM25 и семантических эмбеддингов успешно построены.")

    def search(self, query: str, top_k: int = 10, mode: str = "hybrid") -> Dict[str, Any]:
        if self.engine is None:
            self.build_search_index()

        assert self.engine is not None
        raw_result = self.engine.search(query=query, top_k=top_k, mode=mode)

        formatted_results = []
        for item in raw_result.get("results", []):
            formatted_results.append({
                "source": item.get("source"),
                "table": item.get("table"),
                "columns": item.get("columns", []),
                "score": item.get("score", 0.0),
                "matched_by": item.get("matched_by", []),
            })

        return {
            "query": raw_result.get("query", query),
            "results": formatted_results,
        }


_DEFAULT_PIPELINE: MetadataScannerPipeline | None = None


def get_pipeline() -> MetadataScannerPipeline:
    global _DEFAULT_PIPELINE
    if _DEFAULT_PIPELINE is None:
        _DEFAULT_PIPELINE = MetadataScannerPipeline(config_path="config.json", catalog_path="catalog.json")
        _DEFAULT_PIPELINE.build_search_index()
    return _DEFAULT_PIPELINE


def search(query: str, top_k: int = 10, mode: str = "hybrid") -> Dict[str, Any]:
    pipeline = get_pipeline()
    return pipeline.search(query=query, top_k=top_k, mode=mode)


def main() -> None:
    pipeline = MetadataScannerPipeline(config_path="config.json", catalog_path="catalog.json")

    catalog = pipeline.run_scan(sample_limit=5)
    pipeline.build_search_index(catalog)

    demo_queries = [
        "Где хранятся данные о клиентах?",
        "Найти зарплаты и оклады сотрудников",
        "Персональные данные с телефонами и почтой",
    ]

    print("\n" + "=" * 60)
    print("ДЕМОНСТРАЦИЯ УМНОГО ПОИСКА ПО КАТАЛОГУ")
    print("=" * 60)

    for q in demo_queries:
        print(f"\nЗапрос: {q}")
        response = pipeline.search(q, top_k=3)
        print(json.dumps(response, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
