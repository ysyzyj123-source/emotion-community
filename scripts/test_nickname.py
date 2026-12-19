"""Read-only nickname rule smoke test; no HTTP requests or real account writes."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.services.nickname import valid_nickname

examples = [
    ("微光的云朵", True), ("12的34", True), ("ABC的abcdef", True),
    ("微光的12", True), ("ABC的云朵", True),
    ("零零零零零零", False), ("云的云朵", False), ("1的12", False),
    ("123的12", False), ("A1的微光", False), ("abcdefg的A", False),
]
for name, expected in examples:
    assert valid_nickname(name) == expected, name
    print(name, "PASS")
