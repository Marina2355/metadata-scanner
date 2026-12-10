import json
from pathlib import Path
from typing import Any, Dict, List
from rank_bm25 import BM25Okapi
from src.connectors import create_connector
from src.search.enricher import build_searchable_text, normalize_text

SOURCES = [
    {"id": "chinook_db", "type": "sqlite", "path": "./data/chinook.db"},
    {"id": "hr_data", "type": "csv", "path": "./data/employees.csv"},
    {"id": "finance_data", "type": "csv", "path": "./data/transactions.csv"},
    {"id": "customers_data", "type": "parquet", "path": "./data/customers.parquet"},
]

def load_catalog_tables() -> List[Dict[str, Any]]:
    all_tables: List[Dict[str, Any]] = []
    for src in SOURCES:
        with create_connector(src) as conn:
            meta = conn.extract_metadata(sample_limit=3)
            for table in meta["tables"]:
                all_tables.append({
                    "source_id": meta["source_id"],
                    "table_meta": table,
                })
    return all_tables

def evaluate_mode(tables: List[Dict[str, Any]], queries: List[Dict[str, Any]], enriched: bool) -> float:
    corpus_texts = [
        build_searchable_text(
            item["source_id"],
            item["table_meta"],
            use_synonyms=enriched,
            use_stats_features=enriched,
        )
        for item in tables
    ]
    tokenized_corpus = [normalize_text(doc).split() for doc in corpus_texts]
    bm25 = BM25Okapi(tokenized_corpus)

    hits = 0
    for q_item in queries:
        q_tokens = normalize_text(q_item["query"]).split()
        scores = bm25.get_scores(q_tokens)
        top_idx = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[:3]
        found_tables = {tables[i]["table_meta"]["name"] for i in top_idx if scores[i] > 0}
        if found_tables.intersection(set(q_item["expected_tables"])):
            hits += 1

    return hits / len(queries) if queries else 0.0

def main() -> None:
    tables = load_catalog_tables()
    queries_path = Path("data/hard_queries.json")
    queries = json.loads(queries_path.read_text(encoding="utf-8"))

    raw_hit_rate = evaluate_mode(tables, queries, enriched=False)
    enriched_hit_rate = evaluate_mode(tables, queries, enriched=True)

    print(f"Всего сложных запросов: {len(queries)}")
    print(f"Hit@3 БЕЗ словаря синонимов и признаков: {raw_hit_rate:.2%}")
    print(f"Hit@3 С обогащением (синонимы + признаки): {enriched_hit_rate:.2%}")

if __name__ == "__main__":
    main()
