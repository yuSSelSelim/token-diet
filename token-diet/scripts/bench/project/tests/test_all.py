import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tradebot import config, data, engine, indicators, risk, strategy  # noqa: E402


def test_config_isolated():
    config.load({"risk": 0.5})
    b = config.load()
    assert b["risk"] == 0.02


def test_parse_and_closes():
    c = data.parse_candles(["1,10,12,9,11", "bad", "2,11,13,10,12"])
    assert data.closes(c) == [11.0, 12.0]


def test_parse_skips_non_numeric():
    assert data.parse_candles(["1,a,b,c,d"]) == []


def test_rsi_range():
    up_down = [10, 11, 10, 12, 11, 13, 12, 14, 13, 15, 14, 16, 15, 17, 16]
    v = indicators.rsi(up_down, 14)
    assert 0 <= v <= 100


def test_rsi_all_down_is_zero():
    assert indicators.rsi(list(range(30, 14, -1)), 14) == 0.0


def test_strategy_sell():
    assert strategy.signal(list(range(1, 20)), config.load()) == "sell"


def test_risk_zero_price():
    assert risk.position_size(1000, 0.02, 0, 0.0001) == 0.0


def test_fee_on_sell_reduces_proceeds():
    cfg = config.load()
    st = {"balance": 0.0, "qty": 1.0}
    rows = [f"{i},{p},{p},{p},{p}" for i, p in enumerate(range(1, 20))]
    new, act = engine.step(st, data.parse_candles(rows), cfg)
    assert act == "sell" and new["balance"] < 19.0
