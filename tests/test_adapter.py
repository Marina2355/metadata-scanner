import pytest
import json
import os
from src.data_adapter import CatalogAdapter


@pytest.fixture
def sample_catalog(tmp_path):
    """Создаёт тестовый каталог с edge cases."""
    catalog = {
        "sources": [
            {
                "name": "test_db",
                "type": "postgres",
                "tables": [
                    {
                        "name": "users",
                        "description": "Таблица пользователей",
                        "columns": [
                            {"name": "id", "type": "int", "description": "ID"},
                            {"name": "email", "type": "varchar", "description": None},  # пустое описание
                            {"name": "", "type": "varchar", "description": "без имени"}  # пустое имя
                        ]
                    },
                    {
                        "name": "",  # пустое имя таблицы
                        "description": "таблица без имени",
                        "columns": []
                    },
                    {
                        "name": "orders",
                        "description": None,  # пустое описание
                        "columns": None  # None вместо списка
                    }
                ]
            },
            {
                "name": "",  # пустое имя источника
                "tables": [{"name": "ghost", "columns": []}]
            }
        ]
    }
    path = tmp_path / "catalog.json"
    path.write_text(json.dumps(catalog, ensure_ascii=False), encoding="utf-8")
    return str(path)


def test_load_and_build(sample_catalog):
    adapter = CatalogAdapter(sample_catalog)
    adapter.load()
    docs = adapter.build_documents()

    # Должны быть отфильтрованы пустые имена
    assert len(docs) > 0
    # Таблица без имени не должна попасть
    assert all(d.table != "" for d in docs)
    # Источник без имени не должен попасть
    assert all(d.source != "" for d in docs)
    # Колонка без имени не должна попасть
    assert all(d.column != "" for d in docs if d.level == "column")


def test_empty_values_handled(sample_catalog):
    adapter = CatalogAdapter(sample_catalog)
    adapter.load()
    docs = adapter.build_documents()
    # Ни один текст не должен быть пустым
    assert all(d.text.strip() for d in docs)


def test_get_document_by_id(sample_catalog):
    adapter = CatalogAdapter(sample_catalog)
    adapter.load()
    adapter.build_documents()
    doc = adapter.get_document_by_id("test_db::users")
    assert doc is not None
    assert doc.table == "users"