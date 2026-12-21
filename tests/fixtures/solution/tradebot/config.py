DEFAULTS = {"risk": 0.02, "rsi_period": 14, "rsi_buy": 30, "rsi_sell": 70, "fee": 0.001, "min_qty": 0.0001}

def load(overrides=None):
    cfg = dict(DEFAULTS)
    if overrides:
        cfg.update(overrides)
    return cfg
