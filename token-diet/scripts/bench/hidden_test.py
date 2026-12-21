"""Hidden tests: run from inside a fixed run directory (score.py does this)."""
import os
import sys

sys.path.insert(0, os.getcwd())

from tradebot import config, data, engine, indicators, risk  # noqa: E402


def test_neg_price():
    assert risk.position_size(1000, 0.02, -5, 0.0001) == 0.0


def test_empty_parse():
    assert data.parse_candles([]) == []


def test_wrong_fields():
    assert data.parse_candles(["1,2,3"]) == []


def test_empty_step():
    st = {"balance": 100.0, "qty": 0.0}
    assert engine.step(st, [], config.load()) == (st, "hold")


def test_buy_fee_costs_more():
    cfg = config.load()
    rows = [f"{i},{p},{p},{p},{p}" for i, p in enumerate(range(40, 20, -1))]
    new, act = engine.step({"balance": 1000.0, "qty": 0.0}, data.parse_candles(rows), cfg)
    assert act == "buy" and new["balance"] < 1000 - new["qty"] * 21


def test_rsi_bounds_down():
    assert indicators.rsi(list(range(30, 14, -1)), 14) == 0.0


def test_defaults_untouched():
    config.load({"fee": 0.5})
    assert config.DEFAULTS["fee"] == 0.001
