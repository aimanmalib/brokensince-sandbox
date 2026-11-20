from tinystats import variance

def test_variance():
    assert variance([2, 4, 4, 4, 5, 5, 7, 9]) == 32 / 7
