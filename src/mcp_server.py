import logging
import sys
from pathlib import Path
from typing import Any, Dict

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from mcp.server.fastmcp import FastMCP
from src.catalog_reader import get_schema, list_sources, load_catalog
from main import get_pipeline, search as run_hybrid_search

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    stream=sys.stderr,
)
logger = logging.getLogger("mcp_server")

mcp = FastMCP("Data Discovery Tool")

_CATALOG_DATA: Dict[str, Any] = {}


def _init_server() -> None:
    global _CATALOG_DATA
    try:
        logger.info("Загрузка catalog.json для MCP-сервера...")
        _CATALOG_DATA = load_catalog()
    except Exception as exc:
        logger.error(f"Ошибка загрузки catalog.json: {exc}")
        _CATALOG_DATA = {"sources": []}

    try:
        logger.info("Инициализация поискового движка...")
        get_pipeline()
    except Exception as exc:
        logger.error(f"Ошибка инициализации поиска: {exc}")


@mcp.tool(name="listSources")
def listSources() -> Dict[str, Any]:
    try:
        return list_sources(_CATALOG_DATA)
    except Exception as exc:
        logger.error(f"Ошибка в listSources: {exc}")
        return {"sources": [], "error": {"code": "internal_error", "message": str(exc)}}


@mcp.tool(name="search")
def search(query: str, top_k: int = 10) -> Dict[str, Any]:
    if not isinstance(query, str) or not query.strip():
        return {"query": query if isinstance(query, str) else "", "results": []}

    if not isinstance(top_k, int) or isinstance(top_k, bool):
        return {
            "query": query,
            "results": [],
            "error": {"code": "invalid_param", "message": "Параметр top_k должен быть целым числом"},
        }

    safe_top_k = max(1, min(top_k, 50))

    try:
        return run_hybrid_search(query=query.strip(), top_k=safe_top_k, mode="hybrid")
    except Exception as exc:
        logger.error(f"Ошибка в search: {exc}")
        return {
            "query": query,
            "results": [],
            "error": {"code": "search_error", "message": str(exc)},
        }


@mcp.tool(name="getSchema")
def getSchema(source_id: str, table_name: str) -> Dict[str, Any]:
    if not isinstance(source_id, str) or not source_id.strip():
        return {"error": {"code": "invalid_param", "message": "Параметр source_id обязателен"}}
    if not isinstance(table_name, str) or not table_name.strip():
        return {"error": {"code": "invalid_param", "message": "Параметр table_name обязателен"}}

    try:
        return get_schema(_CATALOG_DATA, source_id.strip(), table_name.strip())
    except Exception as exc:
        logger.error(f"Ошибка в getSchema: {exc}")
        return {"error": {"code": "internal_error", "message": str(exc)}}


_init_server()


if __name__ == "__main__":
    mcp.run(transport="stdio")
