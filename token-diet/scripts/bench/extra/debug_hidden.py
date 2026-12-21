import os
import sys

sys.path.insert(0, os.getcwd())

from stats.core import mean, median, mode, variance  # noqa: E402


def test_mean_single():
    assert mean([5]) == 5


def test_median_unsorted_even():
    assert median([4, 1, 3, 2]) == 2.5


def test_mode_tie_smallest():
    assert mode([3, 1, 3, 1]) == 1


def test_variance_constant():
    assert variance([2, 2]) == 0


def test_empty_all_none():
    assert mean([]) is None and median([]) is None and variance([]) is None
