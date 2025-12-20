# market_data.py
from __future__ import annotations

import json
from typing import Dict, Any, List

import datetime as dt
from pathlib import Path

from pykrx import stock

# [ADD] 키움 업종별 투자자 수급 부착 함수
try:
    from kiwoom_sector_investor__bak import attach_sector_investor_to_snapshot
except ImportError:
    attach_sector_investor_to_snapshot = None


from config import SNAPSHOT_DIR, get_run_trade_date
from utils import date_to_yyyymmdd, date_to_iso

# ============================================
# 지수 스냅샷
# ============================================

INDEX_CODE_MAP = {
    "KOSPI": "1001",
    "KOSDAQ": "2001",
}

def fetch_index_snapshot(d: dt.date) -> Dict[str, Any]:
    """
    KOSPI/KOSDAQ 지수 OHLCV 스냅샷 수집
    - 등락/등락률은 '전일 종가 대비' 기준으로 계산
    """
    ymd = date_to_yyyymmdd(d)
    iso = date_to_iso(d)

    # 전일 종가를 얻기 위해, d 기준으로 며칠 앞까지 범위를 넉넉하게 잡아서 조회
    start_date = d - dt.timedelta(days=10)
    start_ymd = date_to_yyyymmdd(start_date)

    result: Dict[str, Any] = {}

    for market in ["KOSPI", "KOSDAQ"]:
        code = INDEX_CODE_MAP[market]

        # 최근 10영업일 이내 구간에서 데이터 조회
        df = stock.get_index_ohlcv_by_date(start_ymd, ymd, code)
        if df.empty:
            raise RuntimeError(f"[지수] {market} ({code}) 데이터 없음: {start_ymd}~{ymd}")

        # 마지막 행: 오늘, 그 직전 행: 전일 (영업일 기준)
        cur_row = df.iloc[-1]
        if len(df) >= 2:
            prev_row = df.iloc[-2]
            prev_close = float(prev_row["종가"])
        else:
            # 전일 데이터가 없으면 등락/등락률 0 처리
            prev_close = float(cur_row["종가"])

        op = float(cur_row["시가"])
        hi = float(cur_row["고가"])
        lo = float(cur_row["저가"])
        cl = float(cur_row["종가"])
        vol = float(cur_row["거래량"])
        val = float(cur_row["거래대금"])

        change = cl - prev_close
        change_rate = (change / prev_close * 100.0) if prev_close else 0.0

        result[market] = {
            "date": iso,
            "market": market,
            "close": cl,
            "change": change,          # 전일 종가 대비 포인트
            "change_rate": change_rate,  # 전일 종가 대비 등락률(%)
            "open": op,
            "high": hi,
            "low": lo,
            "volume": vol,
            "turnover": val,
            "prev_close": prev_close,   # 필요하면 나중에 쓸 수 있게 같이 저장
        }

    return result


# ============================================
# 수급(투자자별 매매) 스냅샷
# ============================================

def fetch_flow_snapshot(d: dt.date) -> Dict[str, Any]:
    """
    시장별(코스피/코스닥) 투자자 순매수 거래대금 스냅샷

    - pykrx: get_market_trading_value_by_date 사용
      * 인덱스: 날짜
      * 컬럼: 기관합계, 기타법인, 개인, 외국인합계, 전체
      * 기본값: 순매수 거래대금
    """
    ymd = date_to_yyyymmdd(d)
    iso = date_to_iso(d)

    def _one_market(market: str) -> Dict[str, Any]:
        # ★ 여기: by_investor가 아니라 by_date를 사용 ★
        df = stock.get_market_trading_value_by_date(ymd, ymd, market)
        if df.empty:
            raise RuntimeError(f"[수급] {market} 수급 데이터 없음: {ymd}")

        # 인덱스가 날짜이므로 첫 행을 가져온다
        row = df.iloc[0]

        # pykrx가 반환하는 컬럼명 기준
        개인 = float(row.get("개인", 0))
        기관 = float(row.get("기관합계", 0))
        외국인 = float(row.get("외국인합계", 0))  # ← '외국인합계' 주의
        기타법인 = float(row.get("기타법인", 0))

        total = 개인 + 기관 + 외국인 + 기타법인

        return {
            "date": iso,
            "market": market,
            "individual": int(개인),
            "institution": int(기관),
            "foreign": int(외국인),
            "etc_corp": int(기타법인),
            "total": int(total),
        }

    return {
        "date": iso,
        "KOSPI": _one_market("KOSPI"),
        "KOSDAQ": _one_market("KOSDAQ"),
    }


# ============================================
# 업종/섹터 스냅샷
# ============================================
def fetch_sector_snapshot(d: dt.date) -> Dict[str, Any]:
    """
    KOSPI/KOSDAQ 지수 전체 목록을 돌면서
    각 업종/스타일 지수 등락률 수집
    - 등락/등락률은 '전일 종가 대비' 기준으로 계산
    """
    ymd = date_to_yyyymmdd(d)
    iso = date_to_iso(d)

    # 전일 종가 확보용: 최근 10일 범위로 조회
    start_date = d - dt.timedelta(days=10)
    start_ymd = date_to_yyyymmdd(start_date)

    items: List[Dict[str, Any]] = []

    for market in ["KOSPI", "KOSDAQ"]:
        tickers = stock.get_index_ticker_list(market=market)
        for t in tickers:
            name = stock.get_index_ticker_name(t)

            df = stock.get_index_ohlcv_by_date(start_ymd, ymd, t)
            if df.empty:
                continue

            cur_row = df.iloc[-1]
            if len(df) >= 2:
                prev_row = df.iloc[-2]
                prev_close = float(prev_row["종가"])
            else:
                prev_close = float(cur_row["종가"])

            cl = float(cur_row["종가"])

            change = cl - prev_close
            change_rate = (change / prev_close * 100.0) if prev_close else 0.0

            items.append(
                {
                    "date": iso,
                    "code": t,
                    "close": cl,
                    "change": change,          # 전일 종가 대비 포인트
                    "change_rate": change_rate,  # 전일 종가 대비 등락률(%)
                    "name": name,
                    "market": market,
                    "prev_close": prev_close,   # 필요시 활용
                }
            )

    return {
        "date": iso,
        "items": items,
    }

# ============================================
# 스냅샷 생성/저장/로드
# ============================================

def create_daily_snapshot(target_date: dt.date | None = None) -> Dict[str, Any]:
    """
    (1) 지수 / 수급 / 업종 데이터 수집
    (2) snapshot dict 반환
    """
    if target_date is None:
        target_date = get_run_trade_date()

    iso = date_to_iso(target_date)
    print(f"=== 스냅샷 생성: {iso} ===")

    index_block = fetch_index_snapshot(target_date)
    flow_block = fetch_flow_snapshot(target_date)
    sector_block = fetch_sector_snapshot(target_date)

    snapshot: Dict[str, Any] = {
        "date_index_kospi": iso,
        "date_index_kosdaq": iso,
        "date_flow": iso,
        "date_sector": iso,
        "index": index_block,
        "flow": flow_block,
        "sector": sector_block,
    }

    # [ADD] 키움 업종별 투자자 수급 블록 부착 (옵션)
    if attach_sector_investor_to_snapshot is not None:
        try:
            snapshot = attach_sector_investor_to_snapshot(snapshot, target_date)
        except Exception as e:
            # 여기 로그 포맷은 사용자가 요청한 그대로 맞춰둠
            print(f"[WARN] 업종별 투자자 수급 부착 실패: {e}")

    return snapshot




def save_daily_snapshot(snapshot: Dict[str, Any]) -> Path:
    date_str = snapshot.get("date_flow")
    if not date_str:
        raise RuntimeError("snapshot['date_flow']가 없습니다.")

    out_path = SNAPSHOT_DIR / f"{date_str}.json"
    with out_path.open("w", encoding="utf-8") as f:
        json.dump(snapshot, f, ensure_ascii=False, indent=2)

    print(f"✅ 스냅샷 저장 완료: {out_path}")
    return out_path


def load_daily_snapshot(date_str: str) -> Dict[str, Any]:
    path = SNAPSHOT_DIR / f"{date_str}.json"
    if not path.exists():
        raise FileNotFoundError(f"스냅샷 파일이 없습니다: {path}")

    with path.open("r", encoding="utf-8") as f:
        snapshot = json.load(f)
    return snapshot


def load_latest_snapshot() -> Dict[str, Any]:
    files = sorted(SNAPSHOT_DIR.glob("*.json"))
    if not files:
        raise FileNotFoundError(f"스냅샷 JSON이 없습니다: {SNAPSHOT_DIR}")

    latest = files[-1]
    print(f"✅ 최신 스냅샷 파일 로드: {latest.name}")

    with latest.open("r", encoding="utf-8") as f:
        snapshot = json.load(f)
    return snapshot
