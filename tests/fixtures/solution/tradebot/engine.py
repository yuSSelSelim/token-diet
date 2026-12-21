from .data import closes
from .strategy import signal
from .risk import position_size, apply_fee

def step(state, candles, cfg):
    """state: {'balance': float, 'qty': float}. Returns new state and action."""
    prices = closes(candles)
    if not prices:
        return state, "hold"
    price = prices[-1]
    action = signal(prices, cfg)
    if action == "buy" and state["qty"] == 0:
        q = position_size(state["balance"], cfg["risk"], price, cfg["min_qty"])
        if q == 0:
            return state, "hold"
        cost = apply_fee(q * price, cfg["fee"])
        return {"balance": state["balance"] - cost, "qty": q}, "buy"
    if action == "sell" and state["qty"] > 0:
        proceeds = apply_fee(state["qty"] * price, -cfg["fee"])
        return {"balance": state["balance"] + proceeds, "qty": 0.0}, "sell"
    return state, "hold"
