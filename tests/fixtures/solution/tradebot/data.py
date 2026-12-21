def parse_candles(rows):
    """rows: list of 'timestamp,open,high,low,close' strings. Skips malformed rows."""
    out = []
    for r in rows:
        parts = r.split(",")
        if len(parts) != 5:
            continue
        ts, o, h, lo, c = parts
        try:
            out.append({"ts": int(ts), "open": float(o), "high": float(h), "low": float(lo), "close": float(c)})
        except ValueError:
            continue
    return out

def closes(candles):
    return [c["close"] for c in candles]
