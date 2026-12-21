def parse_candles(rows):
    """rows: list of 'timestamp,open,high,low,close' strings. Skips malformed rows."""
    out = []
    for r in rows:
        parts = r.split(",")
        if len(parts) != 5:
            continue
        ts, o, h, lo, c = parts
        out.append({"ts": int(ts), "open": float(o), "high": float(h), "low": float(lo), "close": float(c)})
    return out

def closes(candles):
    return [c["open"] for c in candles]
