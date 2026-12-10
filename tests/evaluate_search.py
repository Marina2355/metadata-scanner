"""
Оценка качества поиска: BM25 vs семантический vs гибридный.
Метрики: Precision@K, Recall@K, NDCG@K (+ MRR).

Запуск:
    python evaluate_search.py --queries test_queries.json --k 5
    python evaluate_search.py --demo          # проверка скрипта на заглушках

Формат test_queries.json (ожидания пишутся ДО запуска поиска!):
[
  {"id": 1, "query": "Где хранятся данные о клиентах?",
   "relevant": ["chinook.Customer"], "note": "RU, синоним клиент/customer"},
  ...
]
Релевантный объект = "источник.таблица".
"""
import argparse, csv, json, math, sys
from pathlib import Path

# ====== 1. ПОДКЛЮЧЕНИЕ К ПОИСКУ КОМАНДЫ (правится под ваш модуль) ======
# Каждая функция должна вернуть список ключей "источник.таблица" по убыванию релевантности.
def _keys(resp):
    seen, out = set(), []
    for r in resp["results"]:
        k = f'{r["source"]}.{r["table"]}'
        if k not in seen:          # убираем дубли (таблица + её колонки)
            seen.add(k); out.append(k)
    return out

def search_bm25(q, top_k):
    from search_module import search_bm25 as f   # TODO: заменить на ваши имена
    return _keys(f(q, top_k))

def search_semantic(q, top_k):
    from search_module import search_semantic as f
    return _keys(f(q, top_k))

def search_hybrid(q, top_k):
    from search_module import search as f        # основной search(query, top_k)
    return _keys(f(q, top_k))

METHODS = {"bm25": search_bm25, "semantic": search_semantic, "hybrid": search_hybrid}

# ====== 2. МЕТРИКИ ======
def precision_at_k(ret, rel, k):
    return sum(1 for x in ret[:k] if x in rel) / k

def recall_at_k(ret, rel, k):
    return sum(1 for x in ret[:k] if x in rel) / len(rel) if rel else 0.0

def ndcg_at_k(ret, rel, k):
    dcg = sum(1 / math.log2(i + 2) for i, x in enumerate(ret[:k]) if x in rel)
    idcg = sum(1 / math.log2(i + 2) for i in range(min(len(rel), k)))
    return dcg / idcg if idcg else 0.0

def mrr(ret, rel, k):
    for i, x in enumerate(ret[:k]):
        if x in rel:
            return 1 / (i + 1)
    return 0.0

# ====== 3. ДЕМО-ЗАГЛУШКИ ======
def _demo_methods():
    fake = {
        "bm25":     ["chinook.Customer", "chinook.Invoice", "hr.Employee", "chinook.Track", "hr.Dept"],
        "semantic": ["hr.Employee", "chinook.Customer", "chinook.Artist", "chinook.Invoice", "hr.Dept"],
        "hybrid":   ["chinook.Customer", "hr.Employee", "chinook.Invoice", "chinook.Artist", "hr.Dept"],
    }
    return {m: (lambda q, k, m=m: fake[m][:k]) for m in fake}

DEMO_QUERIES = [
    {"id": 1, "query": "данные о клиентах", "relevant": ["chinook.Customer"]},
    {"id": 2, "query": "информация о сотрудниках", "relevant": ["hr.Employee"]},
    {"id": 3, "query": "платежи и транзакции", "relevant": ["chinook.Invoice", "chinook.InvoiceLine"]},
]

# ====== 4. ОСНОВНОЙ ЦИКЛ ======
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--queries", default="test_queries.json")
    ap.add_argument("--k", type=int, default=5)
    ap.add_argument("--out", default="eval_results")
    ap.add_argument("--demo", action="store_true")
    a = ap.parse_args()

    if a.demo:
        queries, methods = DEMO_QUERIES, _demo_methods()
    else:
        queries = json.loads(Path(a.queries).read_text(encoding="utf-8"))
        methods = METHODS
    if len(queries) < 15 and not a.demo:
        print(f"⚠ В наборе {len(queries)} запросов, по ТЗ нужно минимум 15", file=sys.stderr)

    rows = []
    for q in queries:
        rel = set(q["relevant"])
        for name, fn in methods.items():
            try:
                ret = fn(q["query"], a.k)
                err = ""
            except Exception as e:
                ret, err = [], repr(e)
            rows.append({
                "id": q["id"], "query": q["query"], "method": name,
                f"P@{a.k}": round(precision_at_k(ret, rel, a.k), 3),
                f"R@{a.k}": round(recall_at_k(ret, rel, a.k), 3),
                f"NDCG@{a.k}": round(ndcg_at_k(ret, rel, a.k), 3),
                "MRR": round(mrr(ret, rel, a.k), 3),
                "returned": " | ".join(ret[:a.k]),
                "expected": " | ".join(sorted(rel)),
                "error": err,
            })

    out = Path(a.out); out.mkdir(exist_ok=True)
    with open(out / "per_query.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=rows[0].keys()); w.writeheader(); w.writerows(rows)

    # Сводка по методам
    cols = [f"P@{a.k}", f"R@{a.k}", f"NDCG@{a.k}", "MRR"]
    md = [f"# Сводка (K={a.k}, запросов: {len(queries)})\n",
          "| Метод | " + " | ".join(cols) + " |", "|---|" + "---|" * len(cols)]
    for m in methods:
        sub = [r for r in rows if r["method"] == m]
        md.append(f"| {m} | " + " | ".join(f"{sum(r[c] for r in sub)/len(sub):.3f}" for c in cols) + " |")

    # Неудачные запросы: метод не нашёл ни одного релевантного / гибрид хуже лучшего одиночного
    md.append("\n# Неудачные запросы\n")
    by_q = {}
    for r in rows:
        by_q.setdefault(r["id"], {})[r["method"]] = r
    key = f"R@{a.k}"
    for qid, d in by_q.items():
        q = next(x for x in queries if x["id"] == qid)
        for m, r in d.items():
            if r[key] == 0:
                md.append(f"- #{qid} «{q['query']}»: **{m}** не нашёл ничего релевантного "
                          f"(ожидалось: {r['expected']}; выдал: {r['returned']})")
        if {"bm25", "semantic", "hybrid"} <= d.keys():
            best = max(d["bm25"][key], d["semantic"][key])
            if d["hybrid"][key] < best:
                md.append(f"- #{qid} «{q['query']}»: **гибрид хуже** лучшего одиночного метода "
                          f"({d['hybrid'][key]} < {best})")
    (out / "summary.md").write_text("\n".join(md), encoding="utf-8")
    print("\n".join(md)); print(f"\nФайлы: {out/'per_query.csv'}, {out/'summary.md'}")

if __name__ == "__main__":
    main()
