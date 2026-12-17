from src.catalog_reader import load_catalog, list_sources, get_schema

data = load_catalog()
print(list_sources(data))
for s in data["sources"]:
    for t in s["tables"]:
        r = get_schema(data, s["source_id"], t["name"])
        status = "ОШИБКА" if "error" in r else f"колонок: {len(r['columns'])}"
        print(s["source_id"], t["name"], status)