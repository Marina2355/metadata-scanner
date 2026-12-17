# Metadata Scanner & Data Discovery Tool

Учебный проект (ТЗ №1 и ТЗ №2): сканер метаданных и система умного гибридного поиска по каталогу данных. Программа подключается к базе данных SQLite и файлам CSV/Parquet, собирает схемы, статистику, PII-метки в `catalog.json` (не изменяя сами данные) и выполняет поиск по запросам на русском и английском языках.

## Возможности
- **Сбор метаданных и профилирование (ТЗ №1):** извлечение таблиц, колонок, типов, количества строк, примеров значений, статистики (`null_count`, `unique_count`, `min`, `max`) и автоматическая детекция персональных данных (`EMAIL`, `PHONE`, `SECRET`).
- **Умный гибридный поиск (ТЗ №2):**
  - **BM25** (`rank-bm25`) с нормализацией (`CamelCase`, `snake_case`, регистр), стеммингом и двуязычным RU/EN словарём синонимов.
  - **Семантический поиск** на базе локальной мультиязычной модели `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` (косинусное сходство эмбеддингов).
  - **Гибридный поиск** с объединением рангов через **Reciprocal Rank Fusion (RRF)** и единым JSON-интерфейсом `search(query, top_k=10)`.

## Как запустить

Требуется Python 3.10 или новее.

1. Клонировать репозиторий и перейти в папку проекта:
   ```bash
   git clone https://github.com
   cd metadata-scanner
   ```

2. Создать и активировать виртуальное окружение:
   - Windows (PowerShell):
     ```powershell
     python -m venv venv
     venv\Scripts\Activate.ps1
     ```
   - Mac / Linux:
     ```bash
     python -m venv venv
     source venv/bin/activate
     ```

3. Установить зависимости:
   ```bash
   pip install -r requirements.txt
   ```

4. Запустить сканер метаданных и демонстрацию умного поиска:
   ```bash
   python main.py
   ```
   В результате обновится файл `catalog.json` и в консоль выведутся примеры гибридного поиска.

## Тесты и оценка качества поиска

- Запуск модульных тестов (`pytest`):
  ```bash
  python -m pytest
  ```

- Запуск оценки качества поиска (BM25 vs Semantic vs Hybrid) на тестовом наборе из 23 запросов:
  ```bash
  python tests/evaluate_search.py --queries tests/test_search.json --out eval_results_v2
  ```

## Структура проекта
- `data/` — тестовые источники данных (`chinook.db`, `employees.csv`, `transactions.csv`, `customers.parquet`).
- `scripts/` — генератор тестовых данных (`generate_data.py`) и скрипт проверки влияния словаря синонимов (`evaluate_quality_impact.py`).
- `src/connectors/` — абстрактный класс `BaseConnector`, коннекторы к БД и файлам, фабрика `create_connector`.
- `src/profiler.py` — сбор описательной статистики и детекция PII (`DataProfiler`).
- `src/data_adapter.py` — преобразование каталога в поисковые документы (`CatalogAdapter`).
- `src/search/` — нормализация, RU/EN синонимы (`enricher.py`) и движок гибридного поиска (`HybridSearchEngine` в `search_engine.py`).
- `tests/` — автотесты (`pytest`), тестовый набор запросов (`test_search.json`) и скрипт расчёта метрик (`evaluate_search.py`).
- `config.json` — конфигурация сканируемых источников.
- `main.py` — точка входа, запускающая полный конвейер и предоставляющая функцию `search(query, top_k)`.
- `catalog.json` — сгенерированный каталог метаданных.
- `search_quality_report.md` — отчёт по сравнительному тестированию методов поиска.

## Алгоритм и ограничения поиска

Поиск реализован в `src/search/search_engine.py` (`HybridSearchEngine`) и работает исключительно по метаданным из `catalog.json` без обращения к исходным таблицам и строкам данных.

1. **Нормализация и обогащение (`src/search/enricher.py`):** названия таблиц и колонок разбиваются из `CamelCase` и `snake_case`, приводятся к нижнему регистру (`ё` → `е`) и дополняются двуязычными синонимами (RU ↔ EN), типами дат и метками персональных данных (`email`, `phone`, `pii`).
2. **Лексический поиск (`bm25`):** использует `Okapi BM25` (`rank-bm25`) с двусторонним расширением запроса синонимами.
3. **Семантический поиск (`semantic`):** кодирует описания таблиц и запрос в 384-мерные векторы с помощью локальной модели `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` и ранжирует по косинусному сходству с порогом отсечения шума `0.25`.
4. **Гибридный поиск (`hybrid`, режим по умолчанию):** объединяет списки кандидатов от BM25 и семантики по формуле Reciprocal Rank Fusion: `score = 1 / (60 + rank_bm25) + 1 / (60 + rank_semantic)`.

**Ограничения:**
* Поиск выполняется на уровне таблиц (`source`, `table`, `columns`), без ранжирования отдельных ячеек.
* Параметр `top_k` ограничен диапазоном от `1` до `50`.
* Для коротких таблиц-справочников без описаний качество лексического поиска зависит от полноты словаря синонимов в `SYNONYMS_DICT`.

## Запуск MCP-сервера (ТЗ №3)

Для подключения Data Discovery Tool к ИИ-агенту реализован MCP-сервер (`src/mcp_server.py`) с транспортом `stdio` и тремя инструментами: `listSources`, `search`, `getSchema`.

### Запуск одной командой

```bash
python src/mcp_server.py
```
{
  "mcpServers": {
    "data-discovery-tool": {
      "command": "python",
      "args": ["src/mcp_server.py"],
      "cwd": "/путь/к/папке/metadata-scanner"
    }
  }
}
