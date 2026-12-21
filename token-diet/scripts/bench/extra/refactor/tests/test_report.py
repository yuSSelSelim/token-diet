import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from report import build_report, product_line, user_line  # noqa: E402


def test_user_line():
    assert user_line({"name": " Ada ", "age": 36}) == "Ada | 36"


def test_user_missing():
    assert user_line({}) == "unknown | -"


def test_product_line():
    assert product_line({"title": "Kalem", "price": 12.5}) == "Kalem | 12.50"


def test_report():
    out = build_report([{"name": "Ada", "age": 1}], [{"title": "X", "price": 1}])
    assert out == "USERS\nAda | 1\nPRODUCTS\nX | 1.00"
