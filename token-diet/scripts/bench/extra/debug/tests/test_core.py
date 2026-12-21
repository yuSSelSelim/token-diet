import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from stats.core import mean, median, mode, variance  # noqa: E402


def test_mean():
    assert mean([1, 2, 3]) == 2


def test_median_odd():
    assert median([3, 1, 2]) == 2


def test_median_even():
    assert median([1, 2, 3, 4]) == 2.5


def test_mode_basic():
    assert mode([1, 2, 2, 3]) == 2


def test_mode_empty():
    assert mode([]) is None


def test_variance():
    assert variance([1, 2, 3, 4]) == 1.25
