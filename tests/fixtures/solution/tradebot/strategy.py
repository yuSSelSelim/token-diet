from .indicators import rsi

def signal(closes, cfg):
    value = rsi(closes, cfg["rsi_period"])
    if value is None:
        return "hold"
    if value < cfg["rsi_buy"]:
        return "buy"
    if value > cfg["rsi_sell"]:
        return "sell"
    return "hold"
