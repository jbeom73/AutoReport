# run_daily_market_report.py
from __future__ import annotations

import datetime as dt
from pathlib import Path

from config import get_run_trade_date
from market_data import create_daily_snapshot, save_daily_snapshot
from kiwoom_sector_investor import attach_sector_investor_to_snapshot
from summary_gen import (
    summarize_daily_market_gemini,
    summarize_daily_issues_gemini,
    fetch_market_news_rss,
)
from top_netbuy import (
    fetch_daily_top_net_buyers,
    format_daily_top_net_buy_section,
    save_top_netbuy_json,
    save_top_netbuy_text,
)

from sector_investor_chart import (
    plot_foreign_institution_top3_sector_pair,
)
from sector_summary_gen import main as generate_sector_summary

from kofia_liquidity_fetcher import (
    update_liquidity_json,
    plot_liquidity,
    create_daily_text_report,
)


OUT_DIR = Path("out")


if __name__ == "__main__":
    print("=== [RUN] 데일리 마켓 리포트 생성 시작 ===")

    # 0) 기준 거래일
    target_date: dt.date = get_run_trade_date()
    iso_date = target_date.strftime("%Y-%m-%d")
    print(f"[STEP 0] 기준 거래일: {iso_date}")

    # 1) 스냅샷 생성
    print("[STEP 1] 데일리 스냅샷 생성...")
    snapshot = create_daily_snapshot(target_date)

    # 2) 업종별 외국인·기관 수급(키움 REST) 붙이기
    print("[STEP 2] 업종별 외국인·기관 수급(키움 REST) 부착...")
    snapshot = attach_sector_investor_to_snapshot(snapshot, base_date=target_date)

    # 3) 스냅샷 저장 → daily_snapshots/YYYY-MM-DD.json
    print("[STEP 3] 스냅샷 저장...")
    save_daily_snapshot(snapshot)

    # 4) 섹션 1: 지수/수급 종합 코멘트 (Gemini)
    print("[STEP 4] 섹션1: 지수/수급 종합 코멘트 생성 (Gemini)...")
    comment = summarize_daily_market_gemini(snapshot, date_str=iso_date)

    # 5) 섹션 2: 이슈/뉴스 요약 (Gemini)
    print("[STEP 5] 섹션2: 이슈/뉴스 요약 생성 (Gemini)...")
    news_items = fetch_market_news_rss(max_items=20)
    issues = summarize_daily_issues_gemini(snapshot, news_items, date_str=iso_date)

    # 6) 섹션 3: 데일리 외국인·기관 순매수 상위 10선
    print("[STEP 6] 섹션3: 외국인·기관 순매수 상위 10선 생성...")
    top_data = fetch_daily_top_net_buyers(target_date, top_n=10)

    # (1) 텍스트 버전
    section3_text = format_daily_top_net_buy_section(top_data, top_n=10)
    save_top_netbuy_text(iso_date, section3_text)

    # (2) JSON 버전
    save_top_netbuy_json(iso_date, top_data)

    # 7) 섹션 4: 업종별 수급 그래프 2장 (KOSPI / KOSDAQ)
    print("[STEP 7] 섹션4: 업종별 수급 그래프(KOSPI/KOSDAQ) 생성...")

    kospi_img_path = OUT_DIR / f"sector_foreign_inst_top3_kospi_{iso_date}.png"
    kosdaq_img_path = OUT_DIR / f"sector_foreign_inst_top3_kosdaq_{iso_date}.png"

    plot_foreign_institution_top3_sector_pair(
        snapshot,
        market="KOSPI",
        save_path=str(kospi_img_path),
    )
    plot_foreign_institution_top3_sector_pair(
        snapshot,
        market="KOSDAQ",
        save_path=str(kosdaq_img_path),
    )

    # 8) 섹션 4: 업종별 수급 요약 텍스트 (Gemini)
    print("[STEP 8] 섹션4: 업종별 수급 요약 텍스트 생성 (Gemini)...")
    generate_sector_summary()

    # 9) 예탁금/신용잔고 JSON 최신화 (KOFIA API)
    print("[STEP 9] KOFIA 예탁금/신용잔고 JSON 업데이트...")
    update_liquidity_json()

    # 10) 예탁금/신용잔고 그래프 + 텍스트 리포트
    print("[STEP 10] 예탁금/신용잔고 그래프 + 텍스트 리포트 생성...")
    plot_liquidity()
    create_daily_text_report()

    print("✅ run_daily_market_report.py 실행 완료")
