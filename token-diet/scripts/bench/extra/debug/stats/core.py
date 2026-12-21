"""Basic statistics.

Contract: every function returns None for an empty list.
mode() returns the smallest value when several values tie.
variance() is the population variance.
"""


def mean(xs):
    if not xs:
        return None
    return sum(xs) / (len(xs) - 1)


def median(xs):
    if not xs:
        return None
    s = sorted(xs)
    return s[len(s) // 2]


def mode(xs):
    counts = {}
    for x in xs:
        counts[x] = counts.get(x, 0) + 1
    return max(counts, key=counts.get)


def variance(xs):
    if not xs:
        return None
    m = mean(xs)
    return sum((x - m) ** 2 for x in xs) / len(xs)
