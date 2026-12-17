"""Единый доступ к catalog.json для инструментов listSources и getSchema."""
import json
from pathlib import Path

DEFAULT_PATH = Path(__file__).resolve().parent.parent / "catalog.json"


def load_catalog(path=DEFAULT_PATH):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def list_sources(catalog):
    return {"sources": [
        {
            "source_id": s["source_id"],
            "source_type": s.get("source_type", "unknown"),
            "tables_count": len(s.get("tables") or []),
        }
        for s in catalog.get("sources") or []
        if s.get("source_id")
    ]}


def _error(code, message):
    return {"error": {"code": code, "message": message}}


def get_schema(catalog, source_id, table_name):
    source = next((s for s in catalog.get("sources") or []
                   if s.get("source_id") == source_id), None)
    if source is None:
        return _error("source_not_found", f"Источник '{source_id}' не найден")

    table = next((t for t in source.get("tables") or []
                  if t.get("name") == table_name), None)
    if table is None:
        return _error("table_not_found",
                      f"Таблица '{table_name}' не найдена в '{source_id}'")

    columns = []
    for c in table.get("columns") or []:
        if not c.get("name"):
            continue
        column = {"name": c["name"], "type": c.get("type") or "unknown"}
        tags = (c.get("stats") or {}).get("pii_tags") or []
        if tags:
            column["tags"] = [t.lower() for t in tags]
        columns.append(column)

    # sample_data, min и max не возвращаются: в них реальные значения
    return {"source": source_id, "table": table_name,
            "columns": columns, "row_count": table.get("row_count")}


if __name__ == "__main__":
    data = load_catalog()
    for result in (list_sources(data),
                   get_schema(data, "chinook_db", "Customer"),
                   get_schema(data, "chinook_db", "NoSuchTable"),
                   list_sources({})):
        print(json.dumps(result, ensure_ascii=False))