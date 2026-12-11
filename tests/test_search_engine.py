from src.search.search_engine import HybridSearchEngine



def get_sample_catalog():
    return [
        {
            "source": "chinook",
            "table": "Customer",
            "columns": ["CustomerId", "FirstName", "LastName", "Email", "Phone"],
            "pii_tags": ["EMAIL", "PHONE"],
            "description": "Информация о клиентах и покупателях",
        },
        {
            "source": "chinook",
            "table": "Invoice",
            "columns": ["InvoiceId", "CustomerId", "InvoiceDate", "Total"],
            "pii_tags": [],
            "description": "Счета, платежи и финансовые транзакции",
        },
        {
            "source": "files",
            "table": "employees",
            "columns": ["employee_id", "full_name", "department", "email"],
            "pii_tags": ["EMAIL"],
            "description": "Список сотрудников компании",
        },
    ]


def test_bm25_exact_match():
    engine = HybridSearchEngine()
    engine.index_catalog(get_sample_catalog())

    res = engine.search_bm25("Customer Email", top_k=2)
    assert len(res) > 0
    assert res[0]["table"] == "Customer"
    assert res[0]["matched_by"] == ["bm25"]


def test_semantic_russian_query():
    engine = HybridSearchEngine()
    engine.index_catalog(get_sample_catalog())

    res = engine.search_semantic("Где хранятся данные о платежах и транзакциях?", top_k=2)
    assert len(res) > 0
    assert res[0]["table"] == "Invoice"
    assert res[0]["matched_by"] == ["semantic"]


def test_hybrid_vs_single_methods():
    engine = HybridSearchEngine()
    engine.index_catalog(get_sample_catalog())

    query = "найти данные о клиентах Customer"
    bm25_res = engine.search_bm25(query, top_k=3)
    sem_res = engine.search_semantic(query, top_k=3)
    hybrid_out = engine.search_hybrid(query, top_k=3)

    assert hybrid_out["query"] == query
    assert len(hybrid_out["results"]) > 0
    top_hit = hybrid_out["results"][0]
    assert top_hit["table"] == "Customer"
    assert "bm25" in top_hit["matched_by"]
    assert "semantic" in top_hit["matched_by"]
    assert len(bm25_res) >= 1 and len(sem_res) >= 1
