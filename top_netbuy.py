from __future__ import annotations

from typing import Dict, Any, List
import datetime as dt
import json

from pykrx import stock

from utils import date_to_yyyymmdd
from config import REPORT_DIR


def _get_top_net_buy_by_investor(
    d: dt.date,
    market: str,         # "KOSPI" / "KOSDAQ"
    investor: str,       # "외국인" / "기관합계"
    top_n: int = 10,
) -> Dict[str, List[Dict[str, Any]]]:
    """
    특정 일자 / 시장 / 투자자별 순매수·순매도 상위 종목을 구함.

    반환 구조:
    {
      "top_buy":  [...],  # 순매수 상위 N개 (amount > 0)
      "top_sell": [...],  # 순매도 상위 N개 (amount < 0)
    }

    amount 값은 '순매수거래대금' 기준 (원 단위, 양수=순매수 / 음수=순매도)
    """
    ymd = date_to_yyyymmdd(d)

    # pykrx 인자 순서: (from, to, market, investor)
    df = stock.get_market_net_purchases_of_equities_by_ticker(
        ymd, ymd, market, investor
    )
    if df.empty:
        return {"top_buy": [], "top_sell": []}

    # --------------------------------------------------
    # 순매수 '거래대금' 컬럼 자동 탐색
    #   1) "순매수" + "대금" 이 모두 포함된 컬럼 우선 (예: "순매수거래대금")
    #   2) 없으면 "순매수" 가 포함된 첫 번째 컬럼로 fallback
    # --------------------------------------------------
    net_col: str | None = None

    # 1) '순매수' + '대금' 들어간 컬럼 우선
    cand_value = [
        c for c in df.columns
        if ("순매수" in str(c)) and ("대금" in str(c))
    ]
    if cand_value:
        net_col = cand_value[0]
    else:
        # 2) 그래도 못 찾으면 '순매수'만 들어간 첫 컬럼
        net_cols = [c for c in df.columns if "순매수" in str(c)]
        if not net_cols:
            raise RuntimeError(f"[순매수] 컬럼을 찾을 수 없습니다: {df.columns.tolist()}")
        net_col = net_cols[0]

    # 디버그 로그(어느 컬럼을 쓰는지 확인용)
    print(f"[top_netbuy] {ymd} {market}/{investor} 순매수 기준 컬럼: {net_col}")

    df = df.fillna(0)
    s = df[net_col].astype(float)

    # 순매수(양수) 상위 N개
    s_buy = s[s > 0].sort_values(ascending=False).head(top_n)
    # 순매도(음수) 절대값 큰 순으로 N개 (가장 음수 큰 것부터)
    s_sell = s[s < 0].sort_values(ascending=True).head(top_n)

    def _to_list(series) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []
        for ticker, amount in series.items():
            try:
                name = stock.get_market_ticker_name(ticker)
            except Exception:
                name = str(ticker)
            out.append(
                {
                    "ticker": str(ticker),
                    "name": name,
                    "amount": float(amount),  # 원 단위 net (양수=순매수, 음수=순매도)
                }
            )
        return out

    return {
        "top_buy": _to_list(s_buy),
        "top_sell": _to_list(s_sell),
    }


def fetch_daily_top_net_buyers(
    target_date: dt.date,
    top_n: int = 10,
) -> Dict[str, Any]:
    """
    날짜 기준, KOSPI/KOSDAQ / 외국인·기관
    각각에 대해 순매수·순매도 상위 N개 종목 목록 수집.
    """
    iso = target_date.strftime("%Y-%m-%d")

    result: Dict[str, Any] = {
        "date": iso,
        "KOSPI": {},
        "KOSDAQ": {},
    }

    for market in ["KOSPI", "KOSDAQ"]:
        result[market] = {
            "foreign": _get_top_net_buy_by_investor(
                target_date, market, "외국인", top_n=top_n
            ),
            "institution": _get_top_net_buy_by_investor(
                target_date, market, "기관합계", top_n=top_n
            ),
        }

    return result


def format_daily_top_net_buy_section(
    top_data: Dict[str, Any],
    top_n: int = 10,
) -> str:
    """
    텍스트 버전 (3번 섹션용 txt)
    - 순매수 10개 / 순매도 10개 모두 포함
    """

    def _safe_name(lst: List[Dict[str, Any]], idx: int) -> str:
        if idx < len(lst):
            return lst[idx]["name"]
        return "-"

    lines: List[str] = []
    lines.append("3. 데일리 외국인·기관 순매수/순매도 상위 10선")
    lines.append("")

    for market in ["KOSPI", "KOSDAQ"]:
        for investor_key, investor_label in [("foreign", "외국인"), ("institution", "기관")]:
            block = top_data.get(market, {}).get(investor_key, {}) or {}
            buys = block.get("top_buy") or []
            sells = block.get("top_sell") or []

            lines.append(f"[{market} {investor_label} 순매수 상위 {top_n}개]")
            for i in range(top_n):
                name = _safe_name(buys, i)
                lines.append(f"{i + 1}. {name}")
            lines.append("")

            lines.append(f"[{market} {investor_label} 순매도 상위 {top_n}개]")
            for i in range(top_n):
                name = _safe_name(sells, i)
                lines.append(f"{i + 1}. {name}")
            lines.append("")

    return "\n".join(lines)


def save_top_netbuy_text(date_str: str, section3_text: str) -> str:
    """
    3번 섹션 텍스트 별도 저장
    파일명: YYYY-MM-DD_3_top_netbuy.txt
    """
    REPORT_DIR.mkdir(exist_ok=True)
    out_path = REPORT_DIR / f"{date_str}_3_top_netbuy.txt"
    out_path.write_text(section3_text, encoding="utf-8")
    print(f"✅ 3번 섹션 txt 저장 완료: {out_path}")
    return str(out_path)


def save_top_netbuy_json(date_str: str, top_data: Dict[str, Any]) -> str:
    """
    3번 섹션 순매수/순매도 데이터를 JSON으로 저장
    파일명: YYYY-MM-DD_3_top_netbuy.json
    """
    REPORT_DIR.mkdir(exist_ok=True)
    path = REPORT_DIR / f"{date_str}_3_top_netbuy.json"
    with path.open("w", encoding="utf-8") as f:
        json.dump(top_data, f, ensure_ascii=False, indent=2)
    print(f"✅ 3번 섹션 순매수/순매도 JSON 저장 완료: {path}")
    return str(path)


def load_top_netbuy_json(date_str: str) -> Dict[str, Any]:
    """
    3번 섹션 순매수/순매도 JSON 로드
    """
    path = REPORT_DIR / f"{date_str}_3_top_netbuy.json"
    if not path.exists():
        raise FileNotFoundError(f"3번 섹션 순매수/순매도 JSON이 없습니다: {path}")
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)
