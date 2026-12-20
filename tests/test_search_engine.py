import pytest
from src.search.search_engine import HybridSearchEngine

@pytest.fixture(scope="module")
def test_search_format():
    engine = SearchEngine("test_catalog.json")
    result = engine.search_hybrid("customer", top_k=5)
    
    assert "query" in result
    assert "results" in result
    assert isinstance(result["results"], list)
    
    if result["results"]:
        first_result = result["results"][0]
        assert "source" in first_result
        assert "table" in first_result
        assert "columns" in first_result
        assert "score" in first_result
        assert "matched_by" in first_result
        assert isinstance(first_result["matched_by"], list)
    search_engine = HybridSearchEngine()
    search_engine.index_catalog(sample_docs)
    return search_engine

def test_search_hybrid_default(engine: HybridSearchEngine):
    res = engine.search("электронная почта клиентов", top_k=5)
    assert res["query"] == "электронная почта клиентов"
    assert len(res["results"]) >= 1
    top = res["results"][0]
    assert top["table"] in ("Customer", "employees")
    assert "bm25" in top["matched_by"]
    assert "semantic" in top["matched_by"]
    assert "sample_data" not in top

def test_search_modes(engine: HybridSearchEngine):
    bm25_res = engine.search("оклады работников", top_k=3, mode="bm25")
    sem_res = engine.search("оклады работников", top_k=3, mode="semantic")
    assert bm25_res["results"][0]["table"] == "employees"
    assert bm25_res["results"][0]["matched_by"] == ["bm25"]
    assert sem_res["results"][0]["table"] == "employees"
    assert sem_res["results"][0]["matched_by"] == ["semantic"]

def test_search_empty_and_spaces(engine: HybridSearchEngine):
    assert engine.search("") == {"query": "", "results": []}
    assert engine.search("   ") == {"query": "", "results": []}

def test_search_top_k_bounds(engine: HybridSearchEngine):
    res_one = engine.search("клиенты", top_k=1)
    assert len(res_one["results"]) == 1
    res_max = engine.search("клиенты", top_k=100)
    assert len(res_max["results"]) <= 50

def test_search_empty_catalog():
    empty_engine = HybridSearchEngine()
    empty_engine.index_catalog([])
    assert empty_engine.search("клиенты") == {"query": "клиенты", "results": []}
