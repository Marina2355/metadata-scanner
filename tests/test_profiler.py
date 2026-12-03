import json
import pandas as pd
from sqlalchemy import create_engine
from src.profiler import DataProfiler

def test_detect_pii():
    emails = ["ivan@mail.ru", "test@gmail.com", "user@yandex.ru"]
    phones = ["+7 (999) 123-45-67", "89991112233", "+1-202-555-0199"]
    
    assert "EMAIL" in DataProfiler.detect_pii(emails, "contact")
    assert "PHONE" in DataProfiler.detect_pii(phones, "mobile")
    assert "SECRET" in DataProfiler.detect_pii(["12345"], "user_password")

def test_csv_profiling():
    df = pd.read_csv("data/employees.csv")
    stats = DataProfiler.profile_dataframe(df)
    
    assert isinstance(stats, dict)
    assert len(stats) > 0
    
    json_output = json.dumps(stats, ensure_ascii=False)
    assert isinstance(json_output, str)

def test_sqlite_profiling():
    engine = create_engine("sqlite:///data/Chinook_Sqlite.sqlite")
    with engine.connect() as conn:
        stats = DataProfiler.profile_sql_column(conn, "Customer", "Email")
        assert stats["null_count"] == 0
        assert "EMAIL" in stats["pii_tags"]
        
        num_stats = DataProfiler.profile_sql_column(conn, "Invoice", "Total", is_numeric_or_date=True)
        assert num_stats["min"] is not None
        assert num_stats["max"] is not None
