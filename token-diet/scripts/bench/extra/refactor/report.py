def user_line(u):
    name = u.get("name")
    if name is None:
        name = "unknown"
    name = name.strip()
    if len(name) > 20:
        name = name[:20]
    age = u.get("age")
    if age is None:
        age_s = "-"
    else:
        age_s = str(age)
    return name + " | " + age_s


def product_line(p):
    title = p.get("title")
    if title is None:
        title = "unknown"
    title = title.strip()
    if len(title) > 20:
        title = title[:20]
    price = p.get("price")
    if price is None:
        price_s = "-"
    else:
        price_s = "%.2f" % price
    return title + " | " + price_s


def build_report(users, products):
    lines = []
    lines.append("USERS")
    for u in users:
        lines.append(user_line(u))
    lines.append("PRODUCTS")
    for p in products:
        lines.append(product_line(p))
    return "\n".join(lines)
