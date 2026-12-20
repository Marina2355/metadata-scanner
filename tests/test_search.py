# tests/test_search.py
import pytest
from search_engine import SearchEngine

@pytest.fixture
def engine():
    return SearchEngine("test_catalog.json")

def test_empty_query(engine):
    result = engine.search_hybrid("", top_k=5)
    assert result["results"] == []

def test_no_results(engine):
    result = engine.search_hybrid("xyz_nonexistent_table_123", top_k=5)
    assert result["results"] == []

def test_hybrid_matches(engine):
    result = engine.search_hybrid("customer", top_k=5)
    assert len(result["results"]) > 0
    # Проверяем, что хотя бы один результат имеет matched_by
    for res in result["results"]:
        assert "matched_by" in res
        assert isinstance(res["matched_by"], list)
