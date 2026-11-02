"""tinystats: a few descriptive statistics in plain Python."""

__version__ = "0.1.0"
__all__ = ['mean', 'median', 'clamp']

def mean(xs):
    """Arithmetic mean of a non-empty sequence."""
    xs = list(xs)
    if not xs:
        raise ValueError("mean() of empty data")
    return sum(xs) / len(xs)


def median(xs):
    """Middle value; the mean of the two middle values when the length is even."""
    s = sorted(xs)
    if not s:
        raise ValueError("median() of empty data")
    n = len(s)
    mid = n // 2
    if n % 2:
        return s[mid]
    return (s[mid - 1] + s[mid]) / 2


def clamp(x, lo, hi):
    """Limit x to the closed range [lo, hi]."""
    if lo > hi:
        raise ValueError("lo must be <= hi")
    return max(lo, min(x, hi))
