# utils.py
from __future__ import annotations

import datetime as dt


def date_to_yyyymmdd(d: dt.date) -> str:
    return d.strftime("%Y%m%d")


def date_to_iso(d: dt.date) -> str:
    return d.strftime("%Y-%m-%d")


def fmt_num(x: float, nd: int = 2) -> str:
    return f"{x:.{nd}f}"


def to_uk(amount: float) -> float:
    """
    원 단위 → 억 원 단위
    """
    try:
        return round(float(amount) / 1e8, 2)
    except Exception:
        return 0.0
