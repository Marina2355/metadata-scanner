# mcp_server.py
from mcp.server.fastmcp import FastMCP
from search_engine import SearchEngine

mcp = FastMCP("DataDiscovery")

# Глобальный экземпляр поисковика (загружается один раз при старте)
search_engine = SearchEngine("catalog.json")

@mcp.tool()
def search(query: str, top_k: int = 10) -> dict:
    """Поиск таблиц и колонок по текстовому запросу."""
    
    # Валидация входных данных
    if not query or not query.strip():
        return {"query": query, "results": []}
    
    # Ограничение top_k
    top_k = max(1, min(top_k, 50))
    
    try:
        results = search_engine.search_hybrid(query, top_k)
        return {
            "query": query,
            "results": results
        }
    except Exception as e:
        # Логирование в stderr
        import sys
        print(f"Error in search: {e}", file=sys.stderr)
        return {"query": query, "results": [], "error": str(e)}
