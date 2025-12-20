# kofia_liquidity_fetcher.py

from __future__ import annotations

import json
import datetime as dt
from pathlib import Path
from typing import List, Tuple, Optional, Dict, Any

import requests
import matplotlib.pyplot as plt

from secret_config import DATA_GO_KR_SERVICE_KEY
from config import SNAPSHOT_DIR, REPORT_DIR


# ============================
# 경로 설정 & 단위 스케일
# ============================

# JSON은 스냅샷 폴더에 통일
JSON_PATH = SNAPSHOT_DIR / "liquidity_daily.json"

OUT_DIR = Path("out")
OUT_PATH = OUT_DIR / "liquidity_deposit_credit.png"

DAILY_REPORT_DIR = REPORT_DIR  # daily_reports 폴더

LAST_N_DAYS: Optional[int] = 250  # 대략 1년 정도

# 원 → 조 단위 변환 (1조 = 1,000,000,000,000원)
SCALER_TO_TRILLION = 1_000_000_000_000


# ============================
# KOFIA OpenAPI 설정
# ============================

SERVICE_KEY = DATA_GO_KR_SERVICE_KEY

BASE_URL = "https://apis.data.go.kr/1160100/service/GetKofiaStatisticsInfoService"
CREDIT_BALANCE_URL = f"{BASE_URL}/getGrantingOfCreditBalanceInfo"
MARKET_FUNDS_URL   = f"{BASE_URL}/getSecuritiesMarketTotalCapitalInfo"

# 기본 조회 기간: 최근 1년
DEFAULT_START_DATE = (dt.date.today() - dt.timedelta(days=365)).strftime("%Y%m%d")
DEFAULT_END_DATE   = dt.date.today().strftime("%Y%m%d")


# ============================
# KOFIA 공통 유틸
# ============================

def _normalize_date(raw: str) -> str:
    """YYYYMMDD → YYYY-MM-DD"""
    raw = (raw or "").strip()
    if len(raw) == 8 and raw.isdigit():
        return f"{raw[0:4]}-{raw[4:6]}-{raw[6:8]}"
    return raw


def _call_kofia_api(url: str, params: Dict[str, Any]) -> List[Dict[str, Any]]:
    """data.go.kr KOFIA API 호출 후 items 리스트 반환"""
    resp = requests.get(url, params=params, timeout=10)

    if resp.status_code != 200:
        print(f"[ERROR] HTTP {resp.status_code}")
        print("=== response text ===")
        print(resp.text[:2000])
        raise RuntimeError(f"KOFIA API 호출 실패 (status={resp.status_code})")

    data = resp.json()
    body = data["response"]["body"]
    items = body.get("items", {}).get("item", [])
    if isinstance(items, dict):
        items = [items]
    return items


def fetch_credit_balance(start_yyyymmdd: str, end_yyyymmdd: str) -> Dict[str, int]:
    """
    신용공여 잔고 (신용거래융자 전체)
    return: { 'YYYY-MM-DD': credit_balance, ... }
    """
    params = {
        "serviceKey": SERVICE_KEY,
        "pageNo": 1,
        "numOfRows": 10000,
        "resultType": "json",
        "beginBasDt": start_yyyymmdd,
        "endBasDt": end_yyyymmdd,
    }

    items = _call_kofia_api(CREDIT_BALANCE_URL, params)
    out: Dict[str, int] = {}

    for it in items:
        bas_dt = _normalize_date(str(it.get("basDt", "")))
        if not bas_dt:
            continue

        raw_amt = it.get("crdTrFingWhl")
        if raw_amt is None:
            continue
        try:
            amt = int(str(raw_amt).replace(",", ""))
        except ValueError:
            continue

        out[bas_dt] = amt

    return out


def fetch_deposit(start_yyyymmdd: str, end_yyyymmdd: str) -> Dict[str, int]:
    """
    증시자금(투자자예탁금)
    return: { 'YYYY-MM-DD': deposit, ... }
    """
    params = {
        "serviceKey": SERVICE_KEY,
        "pageNo": 1,
        "numOfRows": 10000,
        "resultType": "json",
        "beginBasDt": start_yyyymmdd,
        "endBasDt": end_yyyymmdd,
    }

    items = _call_kofia_api(MARKET_FUNDS_URL, params)
    out: Dict[str, int] = {}

    for it in items:
        bas_dt = _normalize_date(str(it.get("basDt", "")))
        if not bas_dt:
            continue

        raw_amt = it.get("invrDpsgAmt")
        if raw_amt is None:
            continue
        try:
            amt = int(str(raw_amt).replace(",", ""))
        except ValueError:
            continue

        out[bas_dt] = amt

    return out


def build_timeseries(
    dep_map: Dict[str, int],
    cr_map: Dict[str, int],
) -> Dict[str, Any]:
    """
    dep_map: {date: deposit}, cr_map: {date: credit_balance}
    → columns + data 구조의 JSON payload
    """
    all_dates = sorted(set(dep_map.keys()) | set(cr_map.keys()))

    rows: List[List[Optional[float]]] = []
    prev_dep: Optional[int] = None
    prev_cr: Optional[int] = None

    for date in all_dates:
        dep = dep_map.get(date)
        cr = cr_map.get(date)

        dep_diff = None
        dep_diff_pct = None
        cr_diff = None
        cr_diff_pct = None

        if prev_dep is not None and dep is not None:
            dep_diff = dep - prev_dep
            if prev_dep != 0:
                dep_diff_pct = round(dep_diff / prev_dep * 100, 4)

        if prev_cr is not None and cr is not None:
            cr_diff = cr - prev_cr
            if prev_cr != 0:
                cr_diff_pct = round(cr_diff / prev_cr * 100, 4)

        rows.append(
            [
                date,
                dep,
                cr,
                dep_diff,
                dep_diff_pct,
                cr_diff,
                cr_diff_pct,
            ]
        )

        prev_dep = dep
        prev_cr = cr

    payload = {
        "columns": [
            "date",
            "deposit",
            "credit_balance",
            "deposit_diff",
            "deposit_diff_pct",
            "credit_diff",
            "credit_diff_pct",
        ],
        "data": rows,
    }
    return payload


def update_liquidity_json(
    start_yyyymmdd: Optional[str] = None,
    end_yyyymmdd: Optional[str] = None,
) -> Path:
    """
    KOFIA OpenAPI에서 예탁금/신용잔고를 내려받아
    JSON_PATH(= SNAPSHOT_DIR/liquidity_daily.json)에 저장.
    """
    if not SERVICE_KEY:
        raise RuntimeError("DATA_GO_KR_SERVICE_KEY가 비어 있습니다. secret_config.py 확인.")

    if start_yyyymmdd is None or end_yyyymmdd is None:
        start_yyyymmdd = DEFAULT_START_DATE
        end_yyyymmdd = DEFAULT_END_DATE

    print(f"[KOFIA] 조회기간: {start_yyyymmdd} ~ {end_yyyymmdd}")

    print("[KOFIA] 신용공여 잔고 조회...")
    cr_map = fetch_credit_balance(start_yyyymmdd, end_yyyymmdd)
    print(f"[KOFIA] 신용공여 잔고 {len(cr_map)}건 수신")

    print("[KOFIA] 증시자금(투자자예탁금) 조회...")
    dep_map = fetch_deposit(start_yyyymmdd, end_yyyymmdd)
    print(f"[KOFIA] 증시자금 {len(dep_map)}건 수신")

    print("[KOFIA] 시계열 병합 및 일별 변화율 계산...")
    payload = build_timeseries(dep_map, cr_map)

    JSON_PATH.parent.mkdir(parents=True, exist_ok=True)
    JSON_PATH.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"[KOFIA] JSON 저장 완료 → {JSON_PATH}")

    return JSON_PATH


# ============================
# 데이터 로딩 (JSON 기준)
# ============================

def load_liquidity_from_json() -> List[Tuple[dt.date, int, int]]:
    if not JSON_PATH.exists():
        raise FileNotFoundError(
            f"{JSON_PATH} 가 없습니다. "
            "먼저 update_liquidity_json() 를 실행해서 JSON을 생성하세요."
        )

    payload = json.loads(JSON_PATH.read_text(encoding="utf-8"))
    columns = payload["columns"]
    data = payload["data"]

    idx_date = columns.index("date")
    idx_dep = columns.index("deposit")
    idx_cr = columns.index("credit_balance")

    rows: List[Tuple[dt.date, int, int]] = []

    for row in data:
        date_str = row[idx_date]
        dep = row[idx_dep]
        cr = row[idx_cr]

        if dep is None or cr is None:
            continue

        y, m, d = map(int, date_str.split("-"))
        rows.append((dt.date(y, m, d), int(dep), int(cr)))

    if LAST_N_DAYS is not None and len(rows) > LAST_N_DAYS:
        rows = rows[-LAST_N_DAYS:]

    return rows


# ============================
# 차트 그리기 (JSON 마지막 데이터 기준)
# ============================

def plot_liquidity():
    rows = load_liquidity_from_json()
    if not rows:
        raise RuntimeError("liquidity_daily.json 에 유효한 데이터가 없습니다.")

    dates = [r[0] for r in rows]
    deposits = [r[1] for r in rows]
    credits = [r[2] for r in rows]

    # 그래프 타이틀용 날짜: JSON 마지막 데이터 기준
    last_date = dates[-1]
    last_date_str = f"{last_date.year}.{last_date.month:02d}.{last_date.day:02d}"

    # 원 → 조 (1조 = 1,000,000,000,000원)
    dep_trill = [v / SCALER_TO_TRILLION for v in deposits]
    cr_trill = [v / SCALER_TO_TRILLION for v in credits]

    # 폰트/스타일
    plt.rcParams["font.family"] = "Malgun Gothic"
    plt.rcParams["axes.unicode_minus"] = False
    plt.rcParams["font.size"] = 10

    TITLE_FS = 15
    LABEL_FS = 12
    TICK_FS = 12
    LEGEND_FS = 10

    fig, ax_left = plt.subplots(figsize=(9, 5))

    color_dep = "#2563EB"   # 예탁금 - 진한 블루
    color_cr  = "#A855F7"   # 신용잔고 - 바이올렛

    line_dep, = ax_left.plot(
        dates,
        dep_trill,
        linewidth=1.8,
        color=color_dep,
        linestyle="-",
        label="고객예탁금",
    )
    ax_left.set_ylabel("고객예탁금 (조원)", fontsize=LABEL_FS)
    ax_left.set_xlabel("날짜", fontsize=LABEL_FS)

    ax_right = ax_left.twinx()
    line_cr, = ax_right.plot(
        dates,
        cr_trill,
        linewidth=1.8,
        color=color_cr,
        linestyle="--",
        label="신용잔고",
    )
    ax_right.set_ylabel("신용잔고 (조원)", fontsize=LABEL_FS)

    ax_left.set_title(
        f"고객예탁금 및 신용잔고 ({last_date_str} 기준)",
        fontsize=TITLE_FS,
    )

    ax_left.margins(x=0.05, y=0.05)
    ax_right.margins(y=0.05)

    ax_left.tick_params(axis="both", labelsize=TICK_FS)
    ax_right.tick_params(axis="y", labelsize=TICK_FS)

    fig.autofmt_xdate(rotation=45)

    fig.subplots_adjust(
        left=0.10,
        right=0.90,
        bottom=0.18,
        top=0.93,
    )

    lines = [line_dep, line_cr]
    labels = [l.get_label() for l in lines]
    ax_left.legend(
        lines,
        labels,
        loc="lower right",
        frameon=True,
        fontsize=LEGEND_FS,
    )

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT_PATH, dpi=120)
    plt.close(fig)

    print(f"[DONE] {OUT_PATH} 에 차트 저장 완료")


# ============================
# 텍스트 리포트 생성
# ============================

def _format_pct(value: Optional[float]) -> str:
    """전 영업일 대비 % 포맷 (+2.6% / -1.0%)"""
    if value is None:
        return "0.0%"
    return f"{value:+.1f}%"


def _previous_business_day(d: dt.date) -> dt.date:
    if d.weekday() == 5:      # 토요일
        return d - dt.timedelta(days=1)
    elif d.weekday() == 6:    # 일요일
        return d - dt.timedelta(days=2)
    return d                  # 월~금


def create_daily_text_report():
    """
    예시 형식 텍스트 파일 생성:

    25.11.28 기준
    고객 예탁금 : 77.9조 (전 영업일 대비 -2.6%)
    신용 잔고 : 21.6조 (전 영업일 대비 -1.0%)
    """
    if not JSON_PATH.exists():
        raise FileNotFoundError(
            f"{JSON_PATH} 가 없습니다. "
            "먼저 update_liquidity_json() 를 실행해서 JSON을 생성하세요."
        )

    payload = json.loads(JSON_PATH.read_text(encoding="utf-8"))
    columns = payload["columns"]
    data = payload["data"]

    idx_date = columns.index("date")
    idx_dep = columns.index("deposit")
    idx_cr = columns.index("credit_balance")
    idx_dep_pct = columns.index("deposit_diff_pct")
    idx_cr_pct = columns.index("credit_diff_pct")

    today = dt.date.today()
    target_date = _previous_business_day(today)

    candidate: Optional[Tuple[dt.date, list]] = None
    for row in data:
        date_str = row[idx_date]
        y, m, d = map(int, date_str.split("-"))
        d_obj = dt.date(y, m, d)
        if d_obj <= target_date:
            if candidate is None or d_obj > candidate[0]:
                candidate = (d_obj, row)

    if candidate is None:
        row = data[-1]
        y, m, d = map(int, row[idx_date].split("-"))
        data_date = dt.date(y, m, d)
    else:
        data_date, row = candidate

    dep = row[idx_dep]
    cr = row[idx_cr]
    dep_pct = row[idx_dep_pct]
    cr_pct = row[idx_cr_pct]

    if dep is None or cr is None:
        raise RuntimeError("선택된 일자의 예탁금/신용잔고 데이터가 없습니다.")

    dep_trill = dep / SCALER_TO_TRILLION
    cr_trill = cr / SCALER_TO_TRILLION

    dep_trill_str = f"{dep_trill:.1f}"
    cr_trill_str = f"{cr_trill:.1f}"

    dep_pct_str = _format_pct(dep_pct)
    cr_pct_str = _format_pct(cr_pct)

    header_date_str = f"{data_date.year % 100:02d}.{data_date.month:02d}.{data_date.day:02d}"

    lines = [
        f"{header_date_str} 기준",
        f"고객 예탁금 : {dep_trill_str}조 (전 영업일 대비 {dep_pct_str})",
        f"신용 잔고 : {cr_trill_str}조 (전 영업일 대비 {cr_pct_str})",
        "",
    ]
    text = "\n".join(lines)

    DAILY_REPORT_DIR.mkdir(parents=True, exist_ok=True)

    filename = f"{target_date:%Y-%m-%d}_5_deposit_credit.txt"
    out_path = DAILY_REPORT_DIR / filename

    out_path.write_text(text, encoding="utf-8")
    print(f"[DONE] {out_path} 에 텍스트 리포트 저장 완료")


# ============================
# main (단독 실행용)
# ============================

if __name__ == "__main__":
    update_liquidity_json()
    plot_liquidity()
    create_daily_text_report()
