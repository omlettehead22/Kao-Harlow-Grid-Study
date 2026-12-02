"""Annualising capital cost.

Plain terms: a battery costs money once, but the optimiser works on one year.
The capital recovery factor (CRF) turns a one-off cost into the equal yearly
payment that repays it over its life at discount rate r - like a mortgage.

    CRF(r, n) = r (1 + r)^n / ((1 + r)^n - 1)          (r > 0)
    CRF(0, n) = 1 / n                                  (limit as r -> 0)

Annualised cost = capex x CRF + fixed O&M per year.
"""
from __future__ import annotations


def crf(r: float, n: float) -> float:
    """Capital recovery factor for real discount rate r and life n years."""
    if n <= 0:
        raise ValueError("lifetime n must be > 0")
    if r < 0:
        raise ValueError("negative discount rate not supported")
    if r == 0:
        return 1.0 / n
    g = (1.0 + r) ** n
    return r * g / (g - 1.0)


def annualised_cost(capex: float, r: float, n: float, fom_frac: float = 0.0) -> float:
    """Yearly cost of a capex spent at year 0; fom_frac = fixed O&M as a share of capex per year."""
    return capex * (crf(r, n) + fom_frac)


def pv_annuity(annual: float, r: float, n: float) -> float:
    """Present value of a constant yearly amount (inverse of crf). Used for cost-of-delay."""
    return annual / crf(r, n)
