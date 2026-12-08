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
