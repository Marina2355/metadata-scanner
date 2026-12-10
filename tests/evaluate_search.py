"""
Оценка качества поиска: BM25 vs семантический vs гибридный.
Метрики: Precision@K, Recall@K, NDCG@K (+ MRR).

Запуск:
    (из корня репозитория)
    python tests/evaluate_search.py --show-catalog            # проверить, как прочитан catalog.json
    python tests/evaluate_search.py --queries tests/test_queries.json --k 5
    python tests/evaluate_search.py --demo                    # проверка скрипта на заглушках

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

# ====== 1. ПОДКЛЮЧЕНИЕ К ПОИСКУ КОМАНДЫ ======
# Скрипт лежит в tests/, поиск — в src/search/search_engine.py (класс HybridSearchEngine).
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

def _norm(s):
    return str(s).strip().lower()

def _keys(items):
    """Список результатов -> список ключей 'источник.таблица' без дублей (регистр не важен)."""
    seen, out = set(), []
    for r in items:
        k = f'{_norm(r.get("source", ""))}.{_norm(r.get("table", ""))}'
        if k not in seen:
            seen.add(k); out.append(k)
    return out

def _flatten_generic(node, source=None):
    """Достаёт из catalog.json объекты вида {source, table, columns, description, pii_tags}.
    Понимает и готовый плоский список, и вложенный формат (источник -> таблицы -> колонки).
    Если формат вашего catalog.json другой — поправьте здесь (проверка: --show-catalog)."""
    if isinstance(node, list):
        for x in node:
            yield from _flatten_generic(x, source)
    elif isinstance(node, dict):
        src = node.get("source") or node.get("source_name") or node.get("database") or source
        tbl = node.get("table") or node.get("table_name") or (node.get("name") if "columns" in node else None)
        if tbl and "columns" in node:
            cols = [c.get("name") or c.get("column_name") if isinstance(c, dict) else c
                    for c in node["columns"]]
            yield {"source": src or "", "table": tbl, "columns": [c for c in cols if c],
                   "description": node.get("description") or "",
                   "pii_tags": node.get("pii_tags") or []}
        else:
            for k, v in node.items():
                if isinstance(v, (list, dict)):
                    nxt = k if (isinstance(v, (list, dict)) and src is None and isinstance(k, str)
                                and k not in ("tables", "sources", "columns")) else src
                    yield from _flatten_generic(v, nxt)

def _flatten_catalog(data):
    """Формат catalog.json команды: {"sources": [{"id": ..., "tables": [{"name": ..., "columns": [...]}]}]}.
    Для каждой таблицы собираем объект {source, table, columns, description, pii_tags}."""
    if isinstance(data, dict) and "sources" in data:
        for src in data["sources"]:
            sid = src.get("id") or src.get("name") or ""
            for t in src.get("tables", []):
                cols = [c for c in t.get("columns", []) if isinstance(c, dict)]
                yield {
                    "source": sid,
                    "table": t.get("name", ""),
                    "columns": [c["name"] for c in cols if c.get("name")],
                    "description": t.get("description") or "",
                    "pii_tags": sorted({tag for c in cols for tag in (c.get("pii_tags") or [])}),
                }
        return
    yield from _flatten_generic(data)

def build_engine(catalog_path):
    from src.search.search_engine import HybridSearchEngine
    data = json.loads(Path(catalog_path).read_text(encoding="utf-8"))
    items = list(_flatten_catalog(data))
    if not items:
        sys.exit("Не удалось разобрать catalog.json — поправьте _flatten_catalog()")
    engine = HybridSearchEngine()
    engine.index_catalog(items)
    return engine, items

def real_methods(engine):
    return {
        "bm25":     lambda q, k: _keys(engine.search_bm25(q, top_k=k)),
        "semantic": lambda q, k: _keys(engine.search_semantic(q, top_k=k)),
        "hybrid":   lambda q, k: _keys(engine.search_hybrid(q, top_k=k)["results"]),
    }

def _to_table(key):
    """'chinook_db.Customer.Email' -> 'chinook_db.customer' (поиск возвращает таблицы, не колонки)."""
    parts = _norm(key).split(".")
    return ".".join(parts[:2])

def load_queries(path):
    """Читает тестовый набор. Понимает список или {"test_cases": [...]}, поля expected/relevant.
    Ожидания вида источник.таблица.колонка сводятся к источник.таблица."""
    raw = Path(path).read_text(encoding="utf-8-sig")
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        # частая беда при копировании: типографские кавычки «» вместо ""
        data = json.loads(raw.replace("«", '"').replace("»", '"').replace("“", '"').replace("”", '"'))
    top_k = None
    if isinstance(data, dict):
        top_k = data.get("top_k")
        data = data.get("test_cases", [])
    out = []
    for q in data:
        exp = q.get("expected", q.get("relevant", []))
        out.append({"id": q["id"], "query": q["query"],
                    "relevant": sorted({_to_table(x) for x in exp}),
                    "expected_raw": exp})
    return out, top_k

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
    ap.add_argument("--k", type=int, default=None, help="по умолчанию берётся top_k из файла, иначе 5")
    ap.add_argument("--out", default="eval_results")
    ap.add_argument("--catalog", default=str(ROOT / "catalog.json"))
    ap.add_argument("--show-catalog", action="store_true", help="показать, как разобран каталог, и выйти")
    ap.add_argument("--demo", action="store_true")
    a = ap.parse_args()

    if a.demo:
        queries = [dict(q, relevant=sorted({_to_table(x) for x in q['relevant']})) for q in DEMO_QUERIES]
        methods = _demo_methods()
    else:
        engine, items = build_engine(a.catalog)
        if a.show_catalog:
            print(f"Объектов в каталоге: {len(items)}")
            for it in items[:5]:
                print(it)
            return
        queries, file_k = load_queries(a.queries)
        a.k = a.k or file_k or 5
        methods = real_methods(engine)
    a.k = a.k or 5
    if len(queries) < 15 and not a.demo:
        print(f"⚠ В наборе {len(queries)} запросов, по ТЗ нужно минимум 15", file=sys.stderr)

    rows = []
    for q in queries:
        rel = set(q["relevant"])
        for name, fn in methods.items():
            try:
                ret = [_norm(x) for x in fn(q["query"], a.k)]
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
    # Ошибки выполнения (если метод упал, а не просто ничего не нашёл)
    errs = {}
    for r in rows:
        if r["error"]:
            errs.setdefault(r["method"], []).append(r["error"])
    if errs:
        md.append("\n# ⚠ Ошибки выполнения (это не качество поиска, а сбой метода)\n")
        for m, e in errs.items():
            md.append(f"- **{m}**: {len(e)} запросов упало, первая ошибка: {e[0]}")
    # Частичные промахи: нашли не всё, что ожидалось
    md.append("\n# Частичные промахи (0 < Recall < 1)\n")
    for r in rows:
        if 0 < r[key] < 1:
            md.append(f"- #{r['id']} «{r['query']}» [{r['method']}] R={r[key]}: "
                      f"выдал {r['returned']}; ожидалось {r['expected']}")
    (out / "summary.md").write_text("\n".join(md), encoding="utf-8")
    print("\n".join(md)); print(f"\nФайлы: {out/'per_query.csv'}, {out/'summary.md'}")

if __name__ == "__main__":
    main()
