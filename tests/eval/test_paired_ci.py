from src.eval.paired_ci import paired_bootstrap_ci


def test_zero_diff_when_identical():
    pairs = [(True, True)] * 50 + [(False, False)] * 50
    mean, lo, hi = paired_bootstrap_ci(pairs, n_boot=1000, seed=0)
    assert mean == 0.0 and lo == 0.0 and hi == 0.0


def test_known_diff_direction():
    pairs = [(True, False)] * 30 + [(True, True)] * 70
    mean, lo, hi = paired_bootstrap_ci(pairs, n_boot=2000, seed=0)
    assert mean == 0.3
    assert lo > 0 and hi > lo
