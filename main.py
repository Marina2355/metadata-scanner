
import json
import logging
from pathlib import Path

import pandas as pd

from src.connectors.factory import create_connector
from src.connectors.database import DatabaseConnector
from src.profiler import DataProfiler


logging.basicConfig(
    level=logging.INFO,
    format="%(levelname)s: %(message)s"
)

logger = logging.getLogger(__name__)


def is_numeric_or_date(data_type: str) -> bool:
    data_type = data_type.lower()

    keywords = (
        "int", "float", "double", "real",
        "numeric", "decimal", "date", "time"
    )

    return any(word in data_type for word in keywords)


def main():
    project_dir = Path(__file__).resolve().parent
    config_path = project_dir / "config.json"

    with open(config_path, "r", encoding="utf-8") as file:
        config = json.load(file)

    output_path = project_dir / config.get("output", "catalog.json")
    sample_limit = config.get("sample_limit", 5)

    catalog = {
        "sources": []
    }

    for source_config in config["sources"]:
        source_config = source_config.copy()

        source_path = Path(source_config["path"])
        if not source_path.is_absolute():
            source_config["path"] = str(
                (project_dir / source_path).resolve()
            )

        connector = None

        try:
            logger.info("Подключение к источнику: %s", source_config["id"])

            connector = create_connector(source_config)
            connector.connect()

            source_result = {
                "id": source_config["id"],
                "type": source_config["type"],
                "tables": []
            }

            tables = connector.get_tables()

            for table_name in tables:
                logger.info("Обработка: %s", table_name)

                schema = connector.get_schema(table_name)
                row_count = connector.get_row_count(table_name)
                sample = connector.get_sample(table_name, sample_limit)

                if isinstance(connector, DatabaseConnector):
                    statistics = {}

                    for column in schema:
                        column_name = column["name"]

                        statistics[column_name] = (
                            DataProfiler.profile_sql_column(
                                connector.connection,
                                table_name,
                                column_name,
                                is_numeric_or_date(
                                    column["type"]
                                )
                            )
                        )
                else:
                    file_path = connector._get_file_path(table_name)

                    if file_path.suffix.lower() == ".csv":
                        dataframe = pd.read_csv(file_path)
                    else:
                        dataframe = pd.read_parquet(file_path)

                    statistics = DataProfiler.profile_dataframe(dataframe)

                columns = []

                for column in schema:
                    column_name = column["name"]

                    columns.append({
                        **column,
                        **statistics.get(column_name, {})
                    })

                source_result["tables"].append({
                    "name": table_name,
                    "row_count": row_count,
                    "columns": columns,
                    "sample": sample
                })

            catalog["sources"].append(source_result)
            logger.info("Источник обработан: %s", source_config["id"])

        except Exception:
            logger.exception(
                "Ошибка при обработке источника: %s",
                source_config["id"]
            )

        finally:
            if connector is not None:
                connector.close()

    with open(output_path, "w", encoding="utf-8") as file:
        json.dump(
            catalog,
            file,
            ensure_ascii=False,
            indent=4,
            default=str,
            allow_nan=False
        )

    logger.info("Каталог сохранён: %s", output_path)


if __name__ == "__main__":
    main()
