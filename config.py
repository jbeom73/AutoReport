# config.py
from __future__ import annotations

import datetime as dt
from pathlib import Path

# 프로젝트 루트 경로
BASE_DIR = Path(__file__).resolve().parent

# 스냅샷 / 리포트 디렉토리
SNAPSHOT_DIR = BASE_DIR / "daily_snapshots"
REPORT_DIR = BASE_DIR / "daily_reports"

for p in (SNAPSHOT_DIR, REPORT_DIR):
    p.mkdir(exist_ok=True)


def get_run_trade_date(today: dt.date | None = None) -> dt.date:
    """
    리포트 기준 '거래일' 계산:
    - 평일(월~금): 오늘
    - 토요일: 금요일 (-1일)
    - 일요일: 금요일 (-2일)
    """
    if today is None:
        today = dt.date.today()

    wd = today.weekday()  # 월=0 ... 일=6
    if wd == 5:  # 토요일
        return today - dt.timedelta(days=1)
    elif wd == 6:  # 일요일
        return today - dt.timedelta(days=2)
    return today
