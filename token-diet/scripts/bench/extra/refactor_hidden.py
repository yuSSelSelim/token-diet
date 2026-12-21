import os
import sys

sys.path.insert(0, os.getcwd())

from report import build_report, product_line, user_line  # noqa: E402


def test_truncate_after_strip():
    assert user_line({"name": "   " + "a" * 25, "age": None}) == "a" * 20 + " | -"


def test_price_none():
    assert product_line({"title": None, "price": None}) == "unknown | -"


def test_price_zero():
    assert product_line({"title": "Z", "price": 0}) == "Z | 0.00"


def test_age_zero():
    assert user_line({"name": "B", "age": 0}) == "B | 0"


def test_empty_report():
    assert build_report([], []) == "USERS\nPRODUCTS"
