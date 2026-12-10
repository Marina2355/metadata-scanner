import random
from datetime import datetime, timedelta
from pathlib import Path
import pandas as pd

DATA_DIR = Path("data")
DATA_DIR.mkdir(parents=True, exist_ok=True)

random.seed(42)
full_names = [
    "Триандофилов Никос",
    "Плиев Рустам",
    "Муриев Михаил",
    "Алборов Виктор",
    "Дамбегов Георгий",
    "Чочуа Ярослав",
    "Горин Юрий",
    "Власов Андрей",
    "Магкаев Азамат",
    "Хубаев Давид",
    "Цахилова Марина",
    "Самбегов Олег",
    "Джигкаев Тамерлан",
    "Дмитриев Богдан",
    "Вдовин Владимир",
    "Швецов Ефим",
]
cities = ["Владикавказ", "Беслан", "Ардон", "Москва", "Алагир", "Дигора", "Моздок"]
departments = ["IT", "Sales", "Finance", "HR", "Marketing"]
statuses = ["completed", "pending", "failed"]

employees = [
    {
        "employee_id": i,
        "full_name": random.choice(full_names),
        "department": random.choice(departments),
        "email": f"user{i}@company.ru" if i % 15 != 0 else None,
        "phone": f"+7 (9{random.randint(10, 99)}) {random.randint(100, 999)}-{random.randint(10, 99)}-{random.randint(10, 99)}",
        "salary": round(random.uniform(60000, 250000), 2),
        "hire_date": (datetime(2020, 1, 1) + timedelta(days=random.randint(0, 1500))).strftime("%Y-%m-%d"),
    }
    for i in range(1, 151)
]
pd.DataFrame(employees).to_csv(DATA_DIR / "employees.csv", index=False)

transactions = [
    {
        "transaction_id": i,
        "customer_id": random.randint(1, 120),
        "amount": round(random.uniform(100.0, 30000.0), 2) if i % 12 != 0 else None,
        "currency": "RUB",
        "status": random.choice(statuses),
        "created_at": (datetime(2025, 1, 1) + timedelta(hours=random.randint(0, 5000))).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    for i in range(1001, 1151)
]
pd.DataFrame(transactions).to_csv(DATA_DIR / "transactions.csv", index=False)

customers = [
    {
        "customer_id": i,
        "email": f"client_{i}@mail.ru",
        "phone": f"+79{random.randint(100000000, 999999999)}",
        "city": random.choice(cities),
        "total_orders": random.randint(1, 50),
    }
    for i in range(1, 151)
]
pd.DataFrame(customers).to_parquet(DATA_DIR / "customers.parquet", index=False)
