import pytest
from kao.economics import crf, annualised_cost, pv_annuity

def test_crf_known_values():
    # hand-checked: 1.03^20 = 1.806111 -> 0.03*1.806111/0.806111
    assert crf(0.03, 20) == pytest.approx(0.067216, abs=1e-6)
    assert crf(0.08, 15) == pytest.approx(0.116830, abs=1e-6)

def test_crf_zero_rate_is_straight_line():
    assert crf(0.0, 20) == pytest.approx(0.05)
    assert crf(1e-9, 20) == pytest.approx(0.05, rel=1e-6)   # continuous at r -> 0

def test_crf_bounds():
    # always >= 1/n (repaying principal) and > r (paying interest)
    for r in (0.03, 0.08, 0.12):
        for n in (10, 15, 25):
            assert crf(r, n) >= 1 / n and crf(r, n) > r

def test_roundtrip_and_annualised():
    assert pv_annuity(crf(0.08, 20), 0.08, 20) == pytest.approx(1.0)
    assert annualised_cost(1000, 0.0, 10, fom_frac=0.02) == pytest.approx(120.0)

@pytest.mark.parametrize("r,n", [(0.05, 0), (-0.01, 10)])
def test_bad_inputs(r, n):
    with pytest.raises(ValueError):
        crf(r, n)
