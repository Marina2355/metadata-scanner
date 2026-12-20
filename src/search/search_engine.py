import logging
from typing import Any, Dict, List
import numpy as np
from rank_bm25 import BM25Okapi
from sentence_transformers import SentenceTransformer
from src.search.enricher import build_searchable_text, get_synonyms_for_token, normalize_text

logger = logging.getLogger("metadata_scanner.search")

class HybridSearchEngine:
    MODEL_NAME = "paraphrase-multilingual-MiniLM-L12-v2"
    MIN_TOP_K = 1
    MAX_TOP_K = 50
    SEMANTIC_THRESHOLD = 0.25

    def __init__(self, model_name: str = MODEL_NAME):
        self.model_name = model_name
        logger.info(f"Загрузка модели эмбеддингов: {model_name}")
        self.model = SentenceTransformer(model_name)
        self.documents: List[Dict[str, Any]] = []
        self.bm25 = None
        self.embeddings = None

    @staticmethod
    def _normalize_and_tokenize(text: str) -> List[str]:
        normalized = normalize_text(text)
        return [token for token in normalized.split() if len(token) > 1]

    @classmethod
    def _expand_query(cls, query: str) -> str:
        tokens = cls._normalize_and_tokenize(query)
        expanded = list(tokens)
        for token in tokens:
            syns = get_synonyms_for_token(token)
            expanded.extend(syns)
        return " ".join(expanded)
def search(query: str, top_k: int = 10) -> dict:
    """
    Returns:
    {
      "query": str,
      "results": [
        {
          "source": str,
          "table": str,
          "columns": List[str],
          "score": float,
          "matched_by": List[str] # ["bm25"], ["semantic"], or ["bm25", "semantic"]
        }
      ]
    }
    """
    @staticmethod
    def _validate_top_k(top_k: int) -> int:
        if not isinstance(top_k, int) or isinstance(top_k, bool):
            raise ValueError("Параметр top_k должен быть целым числом")
        return max(HybridSearchEngine.MIN_TOP_K, min(HybridSearchEngine.MAX_TOP_K, top_k))

    def _build_document_text(self, item: Dict[str, Any]) -> str:
        if item.get("description"):
            return str(item["description"])

        table_meta = {
            "name": item.get("table", ""),
            "row_count": item.get("row_count", 0),
            "columns": [
                {"name": col, "type": ""} if isinstance(col, str) else col
                for col in item.get("columns", [])
            ],
        }
        return build_searchable_text(
            source_id=str(item.get("source", "")),
            table_meta=table_meta,
            use_synonyms=True,
            use_stats_features=True,
        )

    def index_catalog(self, catalog_items: List[Dict[str, Any]]) -> None:
        self.documents = catalog_items or []
        if not self.documents:
            self.bm25 = None
            self.embeddings = None
            logger.warning("Передан пустой список документов для индексации")
            return

        corpus_texts = [self._build_document_text(doc) for doc in self.documents]
        tokenized_corpus = [self._normalize_and_tokenize(text) for text in corpus_texts]
        self.bm25 = BM25Okapi(tokenized_corpus)
        self.embeddings = self.model.encode(
            corpus_texts,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        logger.info(f"Проиндексировано объектов каталога: {len(self.documents)}")

    @staticmethod
    def _format_hit(doc: Dict[str, Any], score: float, methods: List[str]) -> Dict[str, Any]:
        raw_cols = doc.get("columns", [])
        col_names = [
            c.get("name", "") if isinstance(c, dict) else str(c)
            for c in raw_cols
        ]
        return {
            "source": str(doc.get("source", "")),
            "table": str(doc.get("table", "")),
            "columns": col_names,
            "score": round(float(score), 4),
            "matched_by": methods,
        }

    def search_bm25(self, query: str, top_k: int = 10) -> List[Dict[str, Any]]:
        if not isinstance(query, str) or not query.strip() or not self.bm25 or not self.documents:
            return []

        k = self._validate_top_k(top_k)
        expanded_query = self._expand_query(query)
        tokens = self._normalize_and_tokenize(expanded_query)
        if not tokens:
            return []

        scores = self.bm25.get_scores(tokens)
        ranked_indices = np.argsort(scores)[::-1]

        results = []
        for idx in ranked_indices[:k]:
            score = float(scores[idx])
            if score > 0:
                results.append(self._format_hit(self.documents[idx], score, ["bm25"]))
        return results

    def search_semantic(self, query: str, top_k: int = 10) -> List[Dict[str, Any]]:
        if not isinstance(query, str) or not query.strip() or self.embeddings is None or not self.documents:
            return []

        k = self._validate_top_k(top_k)
        query_embedding = self.model.encode(
            [query.strip()],
            normalize_embeddings=True,
            show_progress_bar=False,
        )[0]
        similarities = np.dot(self.embeddings, query_embedding)
        ranked_indices = np.argsort(similarities)[::-1]

        results = []
        for idx in ranked_indices[:k]:
            score = float(similarities[idx])
            if score >= self.SEMANTIC_THRESHOLD:
                results.append(self._format_hit(self.documents[idx], score, ["semantic"]))
        return results

    def search_hybrid(self, query: str, top_k: int = 10, rrf_k: int = 60) -> Dict[str, Any]:
        clean_query = query.strip() if isinstance(query, str) else ""
        k = self._validate_top_k(top_k)

        if not clean_query or not self.documents:
            return {"query": clean_query, "results": []}

        pool_size = min(max(k * 2, 20), self.MAX_TOP_K)
        bm25_results = self.search_bm25(clean_query, top_k=pool_size)
        semantic_results = self.search_semantic(clean_query, top_k=pool_size)

        fused_scores: Dict[str, float] = {}
        doc_registry: Dict[str, Dict[str, Any]] = {}
        matched_methods: Dict[str, set] = {}

        for rank, item in enumerate(bm25_results, start=1):
            doc_key = f"{item['source']}::{item['table']}"
            fused_scores[doc_key] = fused_scores.get(doc_key, 0.0) + 1.0 / (rrf_k + rank)
            doc_registry[doc_key] = item
            matched_methods.setdefault(doc_key, set()).add("bm25")

        for rank, item in enumerate(semantic_results, start=1):
            doc_key = f"{item['source']}::{item['table']}"
            fused_scores[doc_key] = fused_scores.get(doc_key, 0.0) + 1.0 / (rrf_k + rank)
            if doc_key not in doc_registry:
                doc_registry[doc_key] = item
            matched_methods.setdefault(doc_key, set()).add("semantic")

        sorted_keys = sorted(fused_scores.keys(), key=lambda key: fused_scores[key], reverse=True)

        final_results = []
        for key in sorted_keys[:k]:
            entry = doc_registry[key].copy()
            entry["score"] = round(fused_scores[key], 4)
            entry["matched_by"] = sorted(matched_methods[key])
            final_results.append(entry)

        return {
            "query": clean_query,
            "results": final_results,
        }

    def search(self, query: str, top_k: int = 10, mode: str = "hybrid") -> Dict[str, Any]:
        clean_query = query.strip() if isinstance(query, str) else ""
        k = self._validate_top_k(top_k)

        if not clean_query or not self.documents:
            return {"query": clean_query, "results": []}

        selected_mode = (mode or "hybrid").lower().strip()
        if selected_mode == "hybrid":
            return self.search_hybrid(clean_query, top_k=k)
        if selected_mode == "bm25":
            return {"query": clean_query, "results": self.search_bm25(clean_query, top_k=k)}
        if selected_mode == "semantic":
            return {"query": clean_query, "results": self.search_semantic(clean_query, top_k=k)}

        raise ValueError(f"Неподдерживаемый режим поиска: '{mode}'. Доступны: hybrid, bm25, semantic.")
