# sector_summary_gen.py
# 업종별 외국인·기관 수급 요약 텍스트 생성
# - 입력: daily_snapshots/YYYY-MM-DD.json (sector_investor 포함)
# - 출력: daily_reports/YYYY-MM-DD_4_sector_summary.txt

from __future__ import annotations

from pathlib import Path
from typing import Dict, Any, List, Tuple, Optional
import json

from config import SNAPSHOT_DIR, REPORT_DIR
from sector_filter import is_industry_sector
from summary_gen import call_gemini  # 이미 이슈 요약에서 쓰던 LLM 호출 함수 재사용


# ============================================================
# [USER CONFIG] ✅ 여기만 수정
# ============================================================
# 특정 날짜로 고정하고 싶으면 "YYYY-MM-DD"로 지정 (예: "2025-12-18")
# None이면 SNAPSHOT_DIR에서 가장 최신 스냅샷을 사용
FORCE_DATE: Optional[str] = None

# 디버그: 후보/프롬프트 저장(문제 재발 시 원인 추적용)
DEBUG_PRINT_CANDIDATES: bool = True
DEBUG_SAVE_PROMPT: bool = True
DEBUG_OVERWRITE_OUTPUT: bool = True  # 기존 txt 있어도 덮어쓸지


# -------------------------------
# 1) 스냅샷 로드
# -------------------------------
def _load_snapshot() -> tuple[Dict[str, Any], str]:
    """
    SNAPSHOT_DIR에서 스냅샷 로드
    - FORCE_DATE가 있으면 해당 날짜 파일 사용
    - 없으면 가장 최신 스냅샷 사용
    """
    snap_dir = Path(SNAPSHOT_DIR)

    if FORCE_DATE:
        p = snap_dir / f"{FORCE_DATE}.json"
        if not p.exists():
            raise FileNotFoundError(f"스냅샷 파일이 없습니다: {p}")
        with p.open(encoding="utf-8") as f:
            data = json.load(f)
        return data, FORCE_DATE

    snaps = sorted(snap_dir.glob("20*.json"))
    if not snaps:
        raise FileNotFoundError("daily_snapshots 에 스냅샷 파일이 없습니다.")
    latest = snaps[-1]
    with latest.open(encoding="utf-8") as f:
        data = json.load(f)
    date_str = latest.stem  # '2025-11-28'
    return data, date_str


# -------------------------------
# 2) 값 파싱 / TOP3 추출
# -------------------------------
def _parse_signed_amount(s: str | None) -> float:
    """'+8454', '-22286' 같은 문자열을 float으로 변환 (없으면 0.0)."""
    if not s:
        return 0.0
    s = str(s).replace(",", "").strip()
    try:
        return float(s)
    except ValueError:
        return 0.0


def _pick_top3_buy_sell(data: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    ✅ 그래프(sector_investor_chart.py)와 동일:
    - 순매수 후보: net > 0만 모아서 큰 값 TOP3
    - 순매도 후보: net < 0만 모아서 작은 값 TOP3(가장 음수 큰 것부터)
    """
    if not data:
        return [], []

    buys = [it for it in data if (it.get("net") or 0.0) > 0]
    sells = [it for it in data if (it.get("net") or 0.0) < 0]

    buys_sorted = sorted(buys, key=lambda x: x.get("net", 0.0), reverse=True)[:3]
    sells_sorted = sorted(sells, key=lambda x: x.get("net", 0.0))[:3]

    return buys_sorted, sells_sorted


# -------------------------------
# 3) snapshot → data_for_llm 변환 (여기서 필터 적용 + TOP3 결정)
# -------------------------------
def _build_struct_for_llm_from_snapshot(snapshot: Dict[str, Any]) -> Dict[str, Any]:
    """
    snapshot['sector_investor']['markets'] 구조를 LLM용 구조로 변환.

    반환 형태:
    {
      "KOSPI": {
        "foreign": {"buy": [...], "sell": [...]},
        "institution": {"buy": [...], "sell": [...]}
      },
      "KOSDAQ": {
        "foreign": {...},
        "institution": {...}
      }
    }

    ✅ 핵심:
    - name: inds_nm_std 우선, 없으면 inds_nm
    - 필터: is_industry_sector(name)로 지수/스타일/대형주/제조 등 제거
    - TOP3: +/− 분리 후 추출
    """
    si = snapshot.get("sector_investor") or {}
    markets = si.get("markets") or {}

    def build_for_market(market: str) -> Dict[str, Any]:
        rows = markets.get(market, []) or []

        foreign_list: List[Dict[str, Any]] = []
        inst_list: List[Dict[str, Any]] = []

        for row in rows:
            name = (row.get("inds_nm_std") or row.get("inds_nm") or "").strip()
            if not name:
                continue

            # ✅ 여기서 필터 적용
            if not is_industry_sector(name):
                continue

            frgn = _parse_signed_amount(row.get("frgnr_netprps"))
            inst = _parse_signed_amount(row.get("orgn_netprps"))

            foreign_list.append({"sector": name, "net": frgn})
            inst_list.append({"sector": name, "net": inst})

        f_buy, f_sell = _pick_top3_buy_sell(foreign_list)
        i_buy, i_sell = _pick_top3_buy_sell(inst_list)

        return {
            "foreign": {"buy": f_buy, "sell": f_sell},
            "institution": {"buy": i_buy, "sell": i_sell},
        }

    return {
        "KOSPI": build_for_market("KOSPI"),
        "KOSDAQ": build_for_market("KOSDAQ"),
    }


# -------------------------------
# 4) 프롬프트 빌더 (✅ 원본 그대로 유지)
# -------------------------------
def build_sector_summary_prompt_v2(date_str: str, data_for_llm: dict) -> str:
    """
    data_for_llm 예:
    {
      "KOSPI": {
        "foreign": {"buy": [...], "sell": [...]},
        "institution": {"buy": [...], "sell": [...]}
      },
      "KOSDAQ": {
        "foreign": {...},
        "institution": {...}
      }
    }
    """

    def lines_for_block(market: str, investor: str) -> str:
        block = data_for_llm.get(market, {}).get(investor, {})
        buy = block.get("buy", [])
        sell = block.get("sell", [])

        def fmt_items(items: list[dict]) -> str:
            # 내부 데이터는 TOP3까지 주지만, 프롬프트에서는 그냥 참고용 숫자만 넘김
            chunks = []
            for it in items:
                sec = it.get("sector", "")
                net = it.get("net", 0.0)
                chunks.append(f"{sec}({net:.1f})")
            return ", ".join(chunks) if chunks else "없음"

        buy_line = fmt_items(buy)
        sell_line = fmt_items(sell)

        return (
            f"[{market}-{investor} 순매수 후보]\n{buy_line}\n"
            f"[{market}-{investor} 순매도 후보]\n{sell_line}\n"
        )

    kospi_foreign = lines_for_block("KOSPI", "foreign")
    kospi_inst    = lines_for_block("KOSPI", "institution")
    kosdaq_foreign = lines_for_block("KOSDAQ", "foreign")
    kosdaq_inst    = lines_for_block("KOSDAQ", "institution")

    prompt = f"""
당신은 국내 주식시장 데일리 리포트를 작성하는 애널리스트입니다.
아래는 {date_str} 기준 코스피/코스닥 업종별 외국인·기관 순매수/순매도 금액(단위: 억 원) 요약 데이터입니다.

[데이터 (참고용)]
{kospi_foreign}
{kospi_inst}
{kosdaq_foreign}
{kosdaq_inst}

[작성 목적]
- 이 요약은 섹션 4 "업종별 외국인·기관 수급 동향"에서
  코스피/코스닥 업종 수급 그래프 2장(KOSPI 그래프, KOSDAQ 그래프)을 설명하는 텍스트로 사용됩니다.
- 각 시장·주체별(코스피-외국인, 코스피-기관, 코스닥-외국인, 코스닥-기관) 수급을
  아주 짧은 리스트 형태로 정리하는 것이 목표입니다.

[출력 형식]
아래 네 개의 블록을 반드시 이 순서와 형식으로 출력하세요.
각 블록은 "제목 1줄 + 리스트 2줄(수급, 코멘트)"로 구성합니다.

KOSPI-외국인
- 수급: ...
- 코멘트: ...

KOSPI-기관
- 수급: ...
- 코멘트: ...

KOSDAQ-외국인
- 수급: ...
- 코멘트: ...

KOSDAQ-기관
- 수급: ...
- 코멘트: ...

[세부 규칙]
1. 블록 제목은 정확히 아래 네 문자열만 사용하세요.
   - KOSPI-외국인
   - KOSPI-기관
   - KOSDAQ-외국인
   - KOSDAQ-기관

2. 각 블록에서
   - "수급" 줄에는 해당 시장·투자자의
     주요 순매수 업종과 주요 순매도 업종을 한 줄로 요약하세요.
     업종 수는 최대 3개 정도까지만 언급하고,
     규모가 작거나 의미가 약한 업종은 과감하게 생략하거나 "기타"로 묶어도 좋습니다.
     (예: "기계/장비·전기/전자 중심 순매수, 제약·자동차부품 위주 순매도")
   - "코멘트" 줄에는 오늘 수급 패턴의 특징(집중 업종, 방향 등)과
     가능한 범위에서 배경 요인(실적/모멘텀, 정책, 금리·환율, 차익실현, 밸류에이션 등)을
     한 줄(길어야 두 문장)로 요약하세요.

3. 코스피 블록에서는 코스피 데이터만, 코스닥 블록에서는 코스닥 데이터만 사용하세요.
4. 금액은 "+4,300억 수준", "-2,300억 내외"처럼 대략적인 표현으로 써도 괜찮습니다.
5. 한국어로 작성하고, 위에서 제시한 제목과 리스트 형식 외의 문장, 인사말, 추가 섹션은 쓰지 마세요.
6. 마크다운의 리스트 문법("- ")은 그대로 사용해도 됩니다. (HTML로 변환해서 사용할 예정입니다.)

위 규칙을 엄격하게 지켜, 네 개의 블록(KOSPI-외국인, KOSPI-기관, KOSDAQ-외국인, KOSDAQ-기관)을
순서대로 출력하세요.
""".strip()

    return prompt


# -------------------------------
# 5) 메인: 필터링된 Top3 → 프롬프트 → Gemini 호출 → txt 저장
# -------------------------------
def main():
    print("[DEBUG] running:", __file__)

    snapshot, date_str = _load_snapshot()

    if "sector_investor" not in snapshot:
        print("[WARN] snapshot에 'sector_investor' 키가 없습니다. 섹터 요약 생략.")
        return

    out_path = Path(REPORT_DIR) / f"{date_str}_4_sector_summary.txt"
    if out_path.exists() and not DEBUG_OVERWRITE_OUTPUT:
        print(f"[INFO] 이미 섹터 요약 파일이 존재 → {out_path}")
        return

    data_for_llm = _build_struct_for_llm_from_snapshot(snapshot)

    if DEBUG_PRINT_CANDIDATES:
        for m in ["KOSPI", "KOSDAQ"]:
            for inv in ["foreign", "institution"]:
                buy = [x["sector"] for x in data_for_llm[m][inv]["buy"]]
                sell = [x["sector"] for x in data_for_llm[m][inv]["sell"]]
                print(f"[DEBUG] {m}-{inv} BUY :", buy)
                print(f"[DEBUG] {m}-{inv} SELL:", sell)

    prompt = build_sector_summary_prompt_v2(date_str, data_for_llm)

    if DEBUG_SAVE_PROMPT:
        dbg_prompt = Path(REPORT_DIR) / f"{date_str}_4_sector_summary.prompt.txt"
        dbg_prompt.parent.mkdir(parents=True, exist_ok=True)
        dbg_prompt.write_text(prompt, encoding="utf-8")
        print(f"[DEBUG] prompt saved -> {dbg_prompt}")

    print("[INFO] Gemini 호출 시작 (섹터 수급 요약)...")
    summary_text = call_gemini(prompt)
    summary_text = (summary_text or "").strip()

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(summary_text, encoding="utf-8")
    print(f"[OK] 섹터 수급 요약 생성 완료 → {out_path}")


if __name__ == "__main__":
    main()
