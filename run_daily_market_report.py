# run_daily_market_report.py
from __future__ import annotations

import datetime as dt

from config import get_run_trade_date
from market_data import create_daily_snapshot, save_daily_snapshot
from summary_gen import (
    summarize_daily_market_gemini,
    summarize_daily_issues_gemini,
    fetch_market_news_rss,
)
from top_netbuy import (
    fetch_daily_top_net_buyers,
    format_daily_top_net_buy_section,
)
from report_builder import (
    save_top_netbuy_text,
)

from top_netbuy import (
    fetch_daily_top_net_buyers,
    format_daily_top_net_buy_section,
    save_top_netbuy_json,  # ← 추가
)
from report_builder import save_top_netbuy_text

if __name__ == "__main__":
    # 1) 기준 거래일 계산
    target_date = get_run_trade_date()
    iso_date = target_date.strftime("%Y-%m-%d")

    #2) 스냅샷 생성 + 저장
    snapshot = create_daily_snapshot(target_date)
    save_daily_snapshot(snapshot)

    # 3) Gemini로 1번, 2번 섹션 텍스트 생성 + 각자 txt 저장
    comment = summarize_daily_market_gemini(snapshot, date_str=iso_date)
    news_items = fetch_market_news_rss(max_items=20)
    issues = summarize_daily_issues_gemini(snapshot, news_items, date_str=iso_date)

    # 5) 3번 섹션: 데일리 외국인·기관 순매수 상위 10선 (텍스트)
    top_data = fetch_daily_top_net_buyers(target_date, top_n=10)
    section3_text = format_daily_top_net_buy_section(top_data, top_n=10)
    save_top_netbuy_text(iso_date, section3_text)
    # (2) JSON 버전도 같이 저장
    save_top_netbuy_json(iso_date, top_data)

    print("✅ run_daily_market_report.py 실행 완료")