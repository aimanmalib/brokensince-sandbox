# Regression test for #1, from the repro in the issue.
def test_repro():
    from tinystats import median
    assert median([1, 2, 3, 4]) == 2.5
