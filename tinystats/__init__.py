"""tinystats: a few descriptive statistics in plain Python."""

__version__ = "0.5.0"
__all__ = ['mean', 'median', 'clamp', 'percentile', 'mode', 'variance', 'stdev']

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


def percentile(xs, q):
    """q-th percentile (0..100) with linear interpolation between closest ranks."""
    s = sorted(xs)
    if not s:
        raise ValueError("percentile() of empty data")
    if not 0 <= q <= 100:
        raise ValueError("q must be in [0, 100]")
    pos = (len(s) - 1) * q / 100
    lo = int(pos)
    return s[lo] + (s[lo + 1] - s[lo]) * (pos - lo)


def mode(xs):
    """Most common value; the first one seen wins a tie."""
    counts = {}
    for x in xs:
        counts[x] = counts.get(x, 0) + 1
    if not counts:
        raise ValueError("mode() of empty data")
    return max(counts, key=counts.get)


def variance(xs):
    """Sample variance (n - 1 in the denominator)."""
    xs = list(xs)
    if len(xs) < 2:
        raise ValueError("variance() needs at least two values")
    m = mean(xs)
    return sum((x - m) ** 2 for x in xs) / (len(xs) - 1)


def stdev(xs):
    """Sample standard deviation."""
    return variance(xs) ** 0.5
