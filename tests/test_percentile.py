from tinystats import percentile

def test_percentile_middle():
    assert percentile([1, 2, 3, 4, 5], 50) == 3
