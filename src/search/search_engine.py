from typing import Any, Dict, List
import numpy as np
from rank_bm25 import BM25Okapi
from sentence_transformers import SentenceTransformer

from src.search.enricher import get_synonyms_for_token, normalize_text


class HybridSearchEngine:
    MODEL_NAME = "paraphrase-multilingual-MiniLM-L12-v2"

    def __init__(self, model_name: str = MODEL_NAME):
        self.model_name = model_name
        self.model = SentenceTransformer(model_name)
        self.documents: List[Dict[str, Any]] = []
        self.bm25 = None
        self.embeddings = None

    @staticmethod
    def _stem_word(word: str) -> str:
        if len(word) <= 3:
            return word
        ru_suffixes = (
            "ами", "ями", "ому", "ему", "ого", "его", "ыми", "ими",
            "ов", "ев", "ей", "ам", "ям", "ах", "ях", "ом", "ем",
            "ую", "юю", "ая", "яя", "ое", "ее", "ые", "ие", "ый", "ий", "ой",
            "у", "ю", "а", "я", "ы", "и", "е", "о", "ь",
        )
        for suf in ru_suffixes:
            if word.endswith(suf) and len(word) - len(suf) >= 3:
                return word[:-len(suf)]

        en_suffixes = ("ing", "ed", "es", "s")
        for suf in en_suffixes:
            if word.endswith(suf) and len(word) - len(suf) >= 3:
                return word[:-len(suf)]
        return word

    @classmethod
    def _normalize_and_tokenize(cls, text: str) -> List[str]:
        cleaned = normalize_text(text).replace("ё", "е")
        return [cls._stem_word(token) for token in cleaned.split() if len(token) > 1]

    def _build_document_text(self, item: Dict[str, Any]) -> str:
        source_raw = str(item.get("source", ""))
        table_raw = str(item.get("table", ""))
        description_raw = str(item.get("description", ""))

        parts: List[str] = [
            normalize_text(source_raw),
            normalize_text(table_raw),
        ]

        table_syns = get_synonyms_for_token(table_raw)
        if table_syns:
            parts.extend(table_syns)

        if description_raw:
            parts.append(normalize_text(description_raw))

        columns = item.get("columns", [])
        if isinstance(columns, list):
            for col in columns:
                col_str = str(col)
                parts.append(normalize_text(col_str))
                col_syns = get_synonyms_for_token(col_str)
                if col_syns:
                    parts.extend(col_syns)

        tags = item.get("pii_tags", [])
        if isinstance(tags, list):
            for tag in tags:
                tag_str = str(tag)
                parts.append(normalize_text(tag_str))
                tag_syns = get_synonyms_for_token(tag_str)
                if tag_syns:
                    parts.extend(tag_syns)
                if tag_str.upper() in ("EMAIL", "PHONE", "SECRET"):
                    parts.append("персональные данные pii")

        return " ".join(p for p in parts if p).strip()

    def index_catalog(self, catalog_items: List[Dict[str, Any]]) -> None:
        self.documents = catalog_items
        if not self.documents:
            self.bm25 = None
            self.embeddings = None
            return

        corpus_texts = [self._build_document_text(doc) for doc in self.documents]
        tokenized_corpus = [self._normalize_and_tokenize(text) for text in corpus_texts]
        self.bm25 = BM25Okapi(tokenized_corpus)
        self.embeddings = self.model.encode(corpus_texts, normalize_embeddings=True)

    def search_bm25(self, query: str, top_k: int = 10) -> List[Dict[str, Any]]:
        if not self.bm25 or not self.documents:
            return []

        tokens = self._normalize_and_tokenize(query)
        if not tokens:
            return []

        scores = self.bm25.get_scores(tokens)
        ranked_indices = np.argsort(scores)[::-1]

        results = []
        for idx in ranked_indices[:top_k]:
            score = float(scores[idx])
            if score > 0:
                doc = self.documents[idx].copy()
                doc["score"] = round(score, 4)
                doc["matched_by"] = ["bm25"]
                results.append(doc)
        return results

    def search_semantic(self, query: str, top_k: int = 10) -> List[Dict[str, Any]]:
        if self.embeddings is None or not self.documents:
            return []

        clean_query = normalize_text(query).replace("ё", "е")
        query_embedding = self.model.encode([clean_query or query], normalize_embeddings=True)[0]
        similarities = np.dot(self.embeddings, query_embedding)
        ranked_indices = np.argsort(similarities)[::-1]

        results = []
        for idx in ranked_indices[:top_k]:
            score = float(similarities[idx])
            doc = self.documents[idx].copy()
            doc["score"] = round(score, 4)
            doc["matched_by"] = ["semantic"]
            results.append(doc)
        return results

    def search_hybrid(self, query: str, top_k: int = 10, rrf_k: int = 60) -> Dict[str, Any]:
        pool_size = max(top_k * 2, 20)
        bm25_results = self.search_bm25(query, top_k=pool_size)
        semantic_results = self.search_semantic(query, top_k=pool_size)

        fused_scores: Dict[str, float] = {}
        doc_registry: Dict[str, Dict[str, Any]] = {}
        matched_methods: Dict[str, set] = {}

        for rank, item in enumerate(bm25_results, start=1):
            doc_key = f"{item.get('source', '')}::{item.get('table', '')}"
            fused_scores[doc_key] = fused_scores.get(doc_key, 0.0) + 1.0 / (rrf_k + rank)
            doc_registry[doc_key] = item
            matched_methods.setdefault(doc_key, set()).add("bm25")

        for rank, item in enumerate(semantic_results, start=1):
            doc_key = f"{item.get('source', '')}::{item.get('table', '')}"
            fused_scores[doc_key] = fused_scores.get(doc_key, 0.0) + 1.0 / (rrf_k + rank)
            if doc_key not in doc_registry:
                doc_registry[doc_key] = item
            matched_methods.setdefault(doc_key, set()).add("semantic")

        sorted_keys = sorted(fused_scores.keys(), key=lambda k: fused_scores[k], reverse=True)

        final_results = []
        for key in sorted_keys[:top_k]:
            entry = doc_registry[key].copy()
            entry["score"] = round(fused_scores[key], 4)
            entry["matched_by"] = sorted(list(matched_methods[key]))
            final_results.append(entry)

        return {
            "query": query,
            "results": final_results,
        }
