import json
from pathlib import Path

def evaluate_search(expected, found, top_k=5):
    found_top = found[:top_k]
    correct = set(expected) & set(found_top)
    extra = set(found_top) - set(expected)
    missing = set(expected) - set(found_top)
    precision = len(correct) / top_k if top_k else 0
    recall = len(correct) / len(expected) if expected else 0
    
    return {
        "correct": sorted(correct),
        "extra": sorted(extra),
        "missing": sorted(missing),
        "precision": precision,
        "recall": recall
        }


test_file = Path(__file__).parent / "test_search.json"
with open(test_file, "r", encoding="utf-8") as file:
    test_data = json.load(file)
print("колво тестовых запросов:", len(test_data["test_cases"]))

for test in test_data["test_cases"]:
    print("\nЗапрос:", test["query"])
    print("Ожидаемые результаты:", test["expected"])
    
    def test_evaluate_search_calculates_metrics():
        expected = ["A", "B", "C"]
        found = ["A", "X", "B", "Y", "Z"]
        result = evaluate_search(expected, found, top_k=5)
        
        assert result["correct"] == ["A", "B"]
        assert result["extra"] == ["X", "Y", "Z"]
        assert result["missing"] == ["C"]
        assert round(result["precision"], 2) == 0.4
        assert round(result["recall"], 2) == 0.67