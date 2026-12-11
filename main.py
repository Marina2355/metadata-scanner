import json
import re
import numpy as np
from rank_bm25 import BM25Okapi
from sentence_transformers import SentenceTransformer
from typing import List, Dict, Any

SYNONYMS_MAP = {
    "клиент": "customer",
    "сотрудник": "employee",
    "зарплата": "salary",
    "почта": "email",
    "платеж": "invoice"
}

class CatalogPreparator:
    def __init__(self, catalog_path: str = "catalog.json"):
        self.catalog_path = catalog_path
        self.raw_catalog = []
        self.processed_items = [] 

    def load_catalog(self):
        try:
            with open(self.catalog_path, 'r', encoding='utf-8') as f:
                self.raw_catalog = json.load(f)
        except FileNotFoundError:
            print("Файл catalog.json не найден. Использую тестовый каталог.")
            self.raw_catalog = self._get_test_catalog()
        except json.JSONDecodeError:
            raise Exception("Ошибка чтения JSON: файл поврежден.")

    def _get_test_catalog(self) -> List[Dict]:
        return [
            {
                "source": "chinook",
                "tables": [
                    {
                        "name": "Customer",
                        "description": "Информация о клиентах магазина",
                        "columns": [
                            {"name": "CustomerId", "type": "INT", "description": "Уникальный ID"},
                            {"name": "FirstName", "type": "VARCHAR", "description": "Имя"},
                            {"name": "LastName", "type": "VARCHAR", "description": "Фамилия"},
                            {"name": "Email", "type": "VARCHAR", "description": "Электронная почта"}
                        ]
                    },
                    {
                        "name": "Invoice",
                        "description": "Данные о платежах и транзакциях",
                        "columns": [
                            {"name": "InvoiceId", "type": "INT", "description": "ID счета"},
                            {"name": "Total", "type": "FLOAT", "description": "Сумма платежа"},
                            {"name": "BillingAddress", "type": "VARCHAR", "description": "Адрес оплаты"}
                        ]
                    }
                ]
            },
            {
                "source": "hr_db",
                "tables": [
                    {
                        "name": "Employees",
                        "description": "Список сотрудников компании",
                        "columns": [
                            {"name": "EmpId", "type": "INT", "description": "ID сотрудника"},
                            {"name": "FullName", "type": "VARCHAR", "description": "ФИО"},
                            {"name": "Department", "type": "VARCHAR", "description": "Отдел"},
                            {"name": "Salary", "type": "DECIMAL", "description": "Зарплата"}
                        ]
                    }
                ]
            }
        ]

    def normalize_text(self, text: str) -> str:
        if not text:
            return ""
        text = text.lower()
        text = re.sub(r'\s+', ' ', text).strip()
        return text

    def prepare_for_search(self):
        self.load_catalog()
        self.processed_items = []
        
        for source in self.raw_catalog:
            source_name = source.get("source", "unknown")
            tables = source.get("tables", [])
            
            for table in tables:
                table_name = table.get("name", "unknown")
                table_desc = self.normalize_text(table.get("description", ""))
                
                table_text = f"{source_name} {table_name} {table_desc}"
                
                self.processed_items.append({
                    "type": "table",
                    "source": source_name,
                    "table": table_name,
                    "columns": [], 
                    "search_text": table_text,
                    "full_meta": table
                })
                
                columns = table.get("columns", [])
                col_names_for_table = []
                
                for col in columns:
                    col_name = col.get("name", "")
                    col_type = col.get("type", "")
                    col_desc = self.normalize_text(col.get("description", ""))
                    
                    col_text = f"{source_name} {table_name} {col_name} {col_type} {col_desc}"
                    
                    self.processed_items.append({
                        "type": "column",
                        "source": source_name,
                        "table": table_name,
                        "column": col_name,
                        "search_text": col_text,
                        "full_meta": col
                    })
                    col_names_for_table.append(col_name)
                
                for item in self.processed_items:
                    if item["type"] == "table" and item["table"] == table_name and item["source"] == source_name:
                        item["columns"] = col_names_for_table

        return self.processed_items

def expand_query_with_synonyms(query: str) -> str:
    words = query.lower().split()
    expanded_words = []
    for word in words:
        expanded_words.append(word)
        if word in SYNONYMS_MAP:
            expanded_words.append(SYNONYMS_MAP[word])
    return " ".join(expanded_words)

class SearchEngine:
    def __init__(self, items: List[Dict]):
        self.items = items
        self.bm25_index = None
        self.corpus_tokens = []
        self.embeddings = None
        self.model = None
        
        self._init_bm25()
        self._init_semantic_model()

    def _init_bm25(self):
        self.corpus_tokens = [item["search_text"].split() for item in self.items]
        self.bm25_index = BM25Okapi(self.corpus_tokens)

    def _init_semantic_model(self):
        model_name = 'all-MiniLM-L6-v2' 
        print(f"Загрузка модели эмбеддингов: {model_name}...")
        self.model = SentenceTransformer(model_name)
        texts = [item["search_text"] for item in self.items]
        self.embeddings = self.model.encode(texts, convert_to_numpy=True)

    def search_bm25(self, query: str, top_k: int = 10) -> List[Dict]:
        tokenized_query = query.lower().split()
        scores = self.bm25_index.get_scores(tokenized_query)
        top_indices = np.argsort(scores)[::-1][:top_k]
        
        results = []
        for idx in top_indices:
            if scores[idx] > 0:
                results.append({
                    "index": int(idx),
                    "score": float(scores[idx]),
                    "method": "bm25"
                })
        return results

    def search_semantic(self, query: str, top_k: int = 10) -> List[Dict]:
        query_embedding = self.model.encode([query], convert_to_numpy=True)
        
        query_norm = query_embedding / np.linalg.norm(query_embedding)
        items_norm = self.embeddings / np.linalg.norm(self.embeddings, axis=1, keepdims=True)
        
        similarities = np.dot(items_norm, query_norm.T).flatten()
        top_indices = np.argsort(similarities)[::-1][:top_k]
        
        results = []
        for idx in top_indices:
            if similarities[idx] > 0.1: 
                results.append({
                    "index": int(idx),
                    "score": float(similarities[idx]),
                    "method": "semantic"
                })
        return results

    @staticmethod
    def reciprocal_rank_fusion(results_list: List[List[Dict]], k: int = 60) -> Dict[int, float]:
        rrf_scores = {}
        for results in results_list:
            for rank, item in enumerate(results):
                idx = item["index"]
                score = 1.0 / (k + rank)
                rrf_scores[idx] = rrf_scores.get(idx, 0) + score
        return rrf_scores

    def hybrid_search(self, query: str, top_k: int = 10) -> List[Dict]:
        expanded_query = expand_query_with_synonyms(query)
        
        bm25_res = self.search_bm25(expanded_query, top_k=top_k*2)
        semantic_res = self.search_semantic(expanded_query, top_k=top_k*2)
        
        rrf_scores = self.reciprocal_rank_fusion([bm25_res, semantic_res])
        
        sorted_indices = sorted(rrf_scores.keys(), key=lambda x: rrf_scores[x], reverse=True)
        
        final_results = []
        for idx in sorted_indices[:top_k]:
            item = self.items[idx]
            final_results.append({
                "item": item,
                "rrf_score": rrf_scores[idx],
                "matched_by": []
            })
            
            if any(r["index"] == idx for r in bm25_res):
                final_results[-1]["matched_by"].append("bm25")
            if any(r["index"] == idx for r in semantic_res):
                final_results[-1]["matched_by"].append("semantic")
                
        return final_results

class SmartSearchAPI:
    def __init__(self, catalog_path: str = "catalog.json"):
        prep = CatalogPreparator(catalog_path)
        items = prep.prepare_for_search()
        self.engine = SearchEngine(items)
        
    def search(self, query: str, top_k: int = 10) -> Dict:
        hybrid_results = self.engine.hybrid_search(query, top_k)
        
        formatted_results = []
        for res in hybrid_results:
            item = res["item"]
            
            result_entry = {
                "source": item["source"],
                "table": item["table"],
                "score": round(res["rrf_score"], 4),
                "matched_by": res["matched_by"]
            }
            
            if item["type"] == "table":
                result_entry["columns"] = item["columns"]
                result_entry["description"] = item["full_meta"].get("description", "")
            else:
                result_entry["column"] = item["column"]
                result_entry["column_type"] = item["full_meta"].get("type", "")
                result_entry["column_description"] = item["full_meta"].get("description", "")
                
            formatted_results.append(result_entry)
            
        return {
            "query": query,
            "results": formatted_results
        }

def run_quality_tests():
    print("\n" + "="*60)
    print("ЗАПУСК ТЕСТИРОВАНИЯ КАЧЕСТВА")
    print("="*60)
    
    api = SmartSearchAPI()
    
    test_cases = [
        {"query": "где данные о клиентах?", "expected_table": "Customer"},
        {"query": "найти информацию о платежах", "expected_table": "Invoice"},
        {"query": "электронная почта", "expected_table": "Customer"},
        {"query": "сотрудники компании", "expected_table": "Employees"},
        {"query": "зарплата сотрудников", "expected_table": "Employees"},
        {"query": "транзакции", "expected_table": "Invoice"},
        {"query": "имя и фамилия", "expected_table": "Customer"},
        {"query": "адрес оплаты", "expected_table": "Invoice"},
        {"query": "кто работает в отделах", "expected_table": "Employees"},
        {"query": "unique id клиента", "expected_table": "Customer"},
        {"query": "сколько денег заплатили", "expected_table": "Invoice"},
        {"query": "фио работника", "expected_table": "Employees"},
        {"query": "клиент", "expected_table": "Customer"},
        {"query": "счет", "expected_table": "Invoice"},
        {"query": "база hr", "expected_table": "Employees"},
    ]
    
    hits_bm25 = 0
    hits_semantic = 0
    hits_hybrid = 0
    total = len(test_cases)
    K = 3
    
    print(f"{'Query':<30} | {'Expected':<15} | {'BM25':<6} | {'Sem':<6} | {'Hyb':<6}")
    print("-" * 75)
    
    for case in test_cases:
        query = case["query"]
        expected = case["expected_table"]
        
        bm25_res = api.engine.search_bm25(query, top_k=K)
        sem_res = api.engine.search_semantic(query, top_k=K)
        hyb_res = api.engine.hybrid_search(query, top_k=K)
        
        found_tables_bm25 = [api.engine.items[r["index"]]["table"] for r in bm25_res]
        found_tables_sem = [api.engine.items[r["index"]]["table"] for r in sem_res]
        found_tables_hyb = [r["item"]["table"] for r in hyb_res]
        
        is_bm25_hit = 1 if expected in found_tables_bm25 else 0
        is_sem_hit = 1 if expected in found_tables_sem else 0
        is_hyb_hit = 1 if expected in found_tables_hyb else 0
        
        hits_bm25 += is_bm25_hit
        hits_semantic += is_sem_hit
        hits_hybrid += is_hyb_hit
        
        print(f"{query:<30} | {expected:<15} | {is_bm25_hit:<6} | {is_sem_hit:<6} | {is_hyb_hit:<6}")
        
    print("-" * 75)
    print(f"Precision@{K}:")
    print(f"  BM25:     {hits_bm25/total:.2f} ({hits_bm25}/{total})")
    print(f"  Semantic: {hits_semantic/total:.2f} ({hits_semantic}/{total})")
    print(f"  Hybrid:   {hits_hybrid/total:.2f} ({hits_hybrid}/{total})")
    
    return api

if __name__ == "__main__":
    print("Инициализация умного поиска...")
    api = run_quality_tests()
    
    print("\n" + "="*60)
    print("ИНТЕРАКТИВНЫЙ ПРИМЕР")
    print("="*60)
    query = "Найди данные о зарплате"
    print(f"Запрос: {query}")
    res = api.search(query)
    print(json.dumps(res, indent=2, ensure_ascii=False))
