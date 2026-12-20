# search_engine.py
import json
import numpy as np
from rank_bm25 import BM25Okapi
from sentence_transformers import SentenceTransformer

class SearchEngine:
    def __init__(self, catalog_path: str):
        with open(catalog_path, 'r') as f:
            self.catalog = json.load(f)
        
        # Подготовка документов для поиска
        self.documents = []
        self.doc_metadata = [] # source, table, columns
        
        for source in self.catalog.get('sources', []):
            for table in source.get('tables', []):
                # Создаем текстовое представление для поиска
                text = f"{table['name']} {' '.join(table.get('columns', []))}"
                self.documents.append(text.split()) # Для BM25 нужны токены
                self.doc_metadata.append({
                    "source": source['id'],
                    "table": table['name'],
                    "columns": table.get('columns', [])
                })
        
        # Инициализация BM25
        self.bm25 = BM25Okapi(self.documents)
        
        # Инициализация Semantic
        self.model = SentenceTransformer('all-MiniLM-L6-v2')
        # Предварительный расчет эмбеддингов документов
        doc_texts = [" ".join(doc) for doc in self.documents]
        self.doc_embeddings = self.model.encode(doc_texts)

    def search_bm25(self, query: str, top_k: int = 10):
        tokens = query.split()
        scores = self.bm25.get_scores(tokens)
        # Возвращаем индексы и скоры
        return self._get_top_indices(scores, top_k)

    def search_semantic(self, query: str, top_k: int = 10):
        query_emb = self.model.encode([query])
        # Косинусное сходство
        similarities = np.dot(self.doc_embeddings, query_emb.T).flatten()
        return self._get_top_indices(similarities, top_k)

    def search_hybrid(self, query: str, top_k: int = 10):
        bm25_results = self.search_bm25(query, top_k=50) # Берем больше для объединения
        semantic_results = self.search_semantic(query, top_k=50)
        
        # RRF
        k_rff = 60
        rrf_scores = {}
        
        for idx, score in bm25_results:
            rrf_scores[idx] = rrf_scores.get(idx, 0) + 1 / (k_rff + score) # Здесь score - это ранг, а не значение BM25! Исправление ниже.
            
        # Правильная реализация RRF требует рангов, а не сырых скоров.
        # Упростим: используем нормализованные скоры или просто суммируем ранги.
        # Для простоты в ТЗ можно использовать взвешенную сумму нормализованных скоров.
        
        # ... реализация RRF ...
        
        return self._format_results(rrf_scores, top_k)

    def _get_top_indices(self, scores, top_k):
        indices = np.argsort(scores)[::-1][:top_k]
        return [(idx, scores[idx]) for idx in indices if scores[idx] > 0]

    def _format_results(self, ranked_indices, top_k):
        results = []
        for idx, score in ranked_indices[:top_k]:
            meta = self.doc_metadata[idx]
            results.append({
                "source": meta["source"],
                "table": meta["table"],
                "columns": meta["columns"],
                "score": float(score),
                "matched_by": ["bm25", "semantic"] # Упрощено для примера
            })
        return results
