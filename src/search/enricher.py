import re
from typing import Any, Dict, List

SYNONYMS_DICT: Dict[str, List[str]] = {
    "customer": ["клиент", "покупатель", "заказчик", "пользователь", "client", "user"],
    "customers": ["клиенты", "покупатели", "заказчики", "база клиентов", "clients"],
    "employee": ["сотрудник", "работник", "персонал", "кадры", "hr", "staff"],
    "employees": ["сотрудники", "работники", "персонал", "кадры", "hr", "staff"],
    "invoice": ["счет", "чек", "оплата", "платеж", "покупка", "заказ", "payment", "order"],
    "invoices": ["счета", "чеки", "оплаты", "платежи", "покупки", "заказы", "payments"],
    "transaction": ["транзакция", "платеж", "оплата", "перевод", "операция", "payment"],
    "transactions": ["транзакции", "платежи", "оплаты", "переводы", "финансы", "finance"],
    "track": ["трек", "песня", "композиция", "аудио", "музыка", "song", "music"],
    "tracks": ["треки", "песни", "композиции", "музыка", "songs"],
    "album": ["альбом", "пластинка", "релиз", "диск", "release"],
    "albums": ["альбомы", "пластинки", "релизы"],
    "artist": ["артист", "исполнитель", "музыкант", "группа", "певец", "musician", "band"],
    "artists": ["артисты", "исполнители", "музыканты", "группы"],
    "genre": ["жанр", "музыкальный жанр", "стиль", "направление музыки", "style"],
    "genres": ["жанры", "музыкальные жанры", "стили"],
    "playlist": ["плейлист", "подборка", "сборник", "список воспроизведения"],
    "playlists": ["плейлисты", "подборки"],
    "mediatype": ["формат", "форматы", "формат файла", "тип медиа", "формат аудио", "медиа"],
    "email": ["почта", "электронная почта", "емейл", "имейл", "mail", "e-mail", "персональные данные", "pii"],
    "phone": ["телефон", "номер телефона", "мобильный", "контакт", "сотовый", "персональные данные", "pii"],
    "salary": ["зарплата", "оклад", "доход", "выплата", "ставка", "wage", "income"],
    "amount": ["сумма", "стоимость", "цена", "размер платежа", "итого", "total", "price"],
    "total": ["итого", "сумма", "общая стоимость", "чек", "amount"],
    "city": ["город", "населенный пункт", "локация", "адрес", "location"],
    "country": ["страна", "государство", "регион"],
    "department": ["отдел", "департамент", "подразделение", "подразделения"],
    "hire_date": ["дата найма", "дата приема", "принят на работу", "стаж"],
    "created_at": ["дата создания", "время операции", "дата транзакции", "timestamp"],
    "first_name": ["имя", "фио", "персональные данные", "pii"],
    "last_name": ["фамилия", "фио", "персональные данные", "pii"],
    "full_name": ["фио", "имя и фамилия", "полное имя", "персональные данные", "pii"],
}


def normalize_text(text: str) -> str:
    text = text.lower().replace("_", " ").replace("-", " ")
    text = re.sub(r"([a-z])([A-Z])", r"\1 \2", text)
    text = re.sub(r"[^\w\sа-яёa-z0-9]", " ", text, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", text).strip()

def get_synonyms_for_token(token: str) -> List[str]:
    clean = normalize_text(token)
    found = set()
    if clean in SYNONYMS_DICT:
        found.update(SYNONYMS_DICT[clean])
    for part in clean.split():
        if part in SYNONYMS_DICT:
            found.update(SYNONYMS_DICT[part])
    return sorted(found)

def build_searchable_text(
    source_id: str,
    table_meta: Dict[str, Any],
    use_synonyms: bool = True,
    use_stats_features: bool = True,
) -> str:
    table_name = table_meta.get("name", "")
    row_count = table_meta.get("row_count", 0)
    columns = table_meta.get("columns", [])

    parts: List[str] = [
        f"Источник: {normalize_text(source_id)}.",
        f"Таблица: {normalize_text(table_name)}.",
    ]

    if use_synonyms:
        table_syns = get_synonyms_for_token(table_name)
        if table_syns:
            parts.append(f"Синонимы таблицы: {', '.join(table_syns)}.")

    col_descriptions: List[str] = []
    for col in columns:
        col_name = col.get("name", "")
        col_type = col.get("type", "")
        stats = col.get("stats", {})

        col_chunk = [normalize_text(col_name)]

        if use_synonyms:
            col_syns = get_synonyms_for_token(col_name)
            if col_syns:
                col_chunk.append(f"({' '.join(col_syns)})")

        if use_stats_features:
            if "DATE" in col_type.upper() or "TIME" in col_type.upper():
                col_chunk.append("дата время")
            pii_type = stats.get("pii_type") or stats.get("detected_type")
            if pii_type:
                col_chunk.append(f"персональные данные {normalize_text(str(pii_type))}")
            if row_count > 0 and stats.get("unique_count") == row_count:
                col_chunk.append("уникальный идентификатор ключ")

        col_descriptions.append(" ".join(col_chunk))

    parts.append("Колонки: " + "; ".join(col_descriptions) + ".")
    return " ".join(parts)
