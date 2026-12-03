import re
from typing import Any, Dict, List
import pandas as pd
import numpy as np
from sqlalchemy import text
from sqlalchemy.engine import Connection

class DataProfiler:
    EMAIL_REGEX = re.compile(r"^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+$")
    PHONE_REGEX = re.compile(r"^\+?[1-9]\d{0,2}[\s\-]?\(?\d{3}\)?[\s\-]?\d{3}[\s\-]?\d{2}[\s\-]?\d{2}$")

    @classmethod
    def detect_pii(cls, sample_values: List[Any], column_name: str = "") -> List[str]:
        tags = set()
        col_lower = column_name.lower()

        if any(word in col_lower for word in ["password", "passwd", "secret", "token"]):
            tags.add("SECRET")

        clean_samples = [
            str(val).strip()
            for val in sample_values
            if pd.notna(val) and str(val).strip() != ""
        ]

        if not clean_samples:
            return list(tags)

        email_matches = sum(1 for val in clean_samples if cls.EMAIL_REGEX.match(val))
        phone_matches = sum(1 for val in clean_samples if cls.PHONE_REGEX.match(val))

        total = len(clean_samples)
        if email_matches / total >= 0.7:
            tags.add("EMAIL")
        if phone_matches / total >= 0.7:
            tags.add("PHONE")

        return sorted(list(tags))

    @staticmethod
    def _to_json_safe(value: Any) -> Any:
        if pd.isna(value) or value is None:
            return None
        if isinstance(value, (np.integer, int)):
            return int(value)
        if isinstance(value, (np.floating, float)):
            return round(float(value), 4)
        if isinstance(value, (pd.Timestamp, np.datetime64)):
            return str(value)
        return str(value)

    @classmethod
    def profile_dataframe(cls, df: pd.DataFrame) -> Dict[str, Dict[str, Any]]:
        stats_result = {}
        total_rows = len(df)

        for col in df.columns:
            series = df[col]
            null_count = int(series.isnull().sum())
            unique_count = int(series.nunique(dropna=True))

            min_val = None
            max_val = None

            if pd.api.types.is_numeric_dtype(series) or pd.api.types.is_datetime64_any_dtype(series):
                if not series.dropna().empty:
                    min_val = cls._to_json_safe(series.min())
                    max_val = cls._to_json_safe(series.max())

            samples_for_pii = series.dropna().head(20).tolist()
            pii_tags = cls.detect_pii(samples_for_pii, column_name=str(col))

            stats_result[str(col)] = {
                "null_count": null_count,
                "null_percentage": round((null_count / total_rows * 100), 2) if total_rows > 0 else 0.0,
                "unique_count": unique_count,
                "min": min_val,
                "max": max_val,
                "pii_tags": pii_tags,
            }

        return stats_result

    @classmethod
    def profile_sql_column(
        cls, conn: Connection, table_name: str, column_name: str, is_numeric_or_date: bool = False
    ) -> Dict[str, Any]:
        safe_table = f'"{table_name}"'
        safe_col = f'"{column_name}"'

        min_max_sql = f", MIN({safe_col}) as min_val, MAX({safe_col}) as max_val" if is_numeric_or_date else ""

        query = text(f"""
            SELECT 
                COUNT(*) as total_rows,
                COUNT(*) - COUNT({safe_col}) as null_count,
                COUNT(DISTINCT {safe_col}) as unique_count
                {min_max_sql}
            FROM {safe_table}
        """)

        row = conn.execute(query).mappings().first()
        total_rows = row["total_rows"] or 0
        null_count = row["null_count"] or 0
        unique_count = row["unique_count"] or 0

        sample_query = text(f"SELECT {safe_col} FROM {safe_table} WHERE {safe_col} IS NOT NULL LIMIT 20")
        samples = [r[0] for r in conn.execute(sample_query).fetchall()]

        return {
            "null_count": int(null_count),
            "null_percentage": round((null_count / total_rows * 100), 2) if total_rows > 0 else 0.0,
            "unique_count": int(unique_count),
            "min": cls._to_json_safe(row.get("min_val")) if is_numeric_or_date else None,
            "max": cls._to_json_safe(row.get("max_val")) if is_numeric_or_date else None,
            "pii_tags": cls.detect_pii(samples, column_name=column_name),
        }
