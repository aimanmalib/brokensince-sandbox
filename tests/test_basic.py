import pytest
from tinystats import mean, median, clamp

def test_mean():
    assert mean([1, 2, 3, 4]) == 2.5

def test_median_odd():
    assert median([3, 1, 2]) == 2

def test_clamp():
    assert clamp(5, 0, 3) == 3
    with pytest.raises(ValueError):
        clamp(1, 3, 0)
