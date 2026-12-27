"""Deterministic banking calculations. The language model never does arithmetic."""
from __future__ import annotations

from datetime import date
from decimal import ROUND_HALF_UP, Decimal


def fd_maturity_estimate(principal: float, rate_pa: float, start: str, maturity: str) -> Decimal:
    """Quarterly compounding, the common convention for Indian term deposits.
    An estimate: the bank's own records decide the final amount."""
    years = Decimal((date.fromisoformat(maturity) - date.fromisoformat(start)).days) / Decimal(365)
    p, r = Decimal(str(principal)), Decimal(str(rate_pa)) / Decimal(400)
    amount = p * (Decimal(1) + r) ** (Decimal(4) * years)
    return amount.quantize(Decimal("1"), rounding=ROUND_HALF_UP)


def rd_estimate(monthly: float, rate_pa: float, months: int) -> Decimal:
    """What a sum put in every month grows to, interest added every quarter, at the rate the CALLER was quoted."""
    r = Decimal(str(rate_pa)) / Decimal(400)
    total = sum((Decimal(str(monthly)) * (1 + r) ** (Decimal(k) / 3) for k in range(1, months + 1)), Decimal(0))
    return total.quantize(Decimal("1"), rounding=ROUND_HALF_UP)


def savings_interest(balance: float, slabs: list[tuple[float, str]], years: float = 1) -> Decimal | None:
    """Interest on an unchanged savings balance: each slab's rate only on the part of the balance inside it."""
    left, low, total = Decimal(str(balance)), Decimal(0), Decimal(0)
    for top, rate in slabs:
        part = min(left, Decimal(str(top)) - low)
        total, left, low = total + part * Decimal(str(rate)) / 100, left - part, Decimal(str(top))
        if left <= 0:
            return (total * Decimal(str(years))).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    return None                                  # above the last slab the branch gives the rate


def emi_estimate(principal: float, rate_pa: float, years: float) -> Decimal:
    """The usual reducing-balance instalment, at the rate the CALLER was quoted. HaanJi never supplies the rate itself."""
    months = int((Decimal(str(years)) * 12).to_integral_value(rounding=ROUND_HALF_UP))
    p, r = Decimal(str(principal)), Decimal(str(rate_pa)) / Decimal(1200)
    if months < 1 or r <= 0:
        raise ValueError("an instalment needs a rate and at least one month")
    grown = (Decimal(1) + r) ** months
    return (p * r * grown / (grown - 1)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
