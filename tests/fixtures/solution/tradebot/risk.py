def position_size(balance, risk, price, min_qty):
    if price <= 0:
        return 0.0
    qty = balance * risk / price
    return qty if qty > min_qty else 0.0

def apply_fee(amount, fee):
    return amount * (1 + fee)
