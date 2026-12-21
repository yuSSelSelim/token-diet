def _clip(s):
    return ("unknown" if s is None else s).strip()[:20]


def _line(label, value, fmt):
    return _clip(label) + " | " + ("-" if value is None else fmt(value))


def user_line(u):
    return _line(u.get("name"), u.get("age"), str)


def product_line(p):
    return _line(p.get("title"), p.get("price"), lambda v: "%.2f" % v)


def build_report(users, products):
    return "\n".join(
        ["USERS", *map(user_line, users), "PRODUCTS", *map(product_line, products)]
    )
