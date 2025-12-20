# =========================================================
# kiwoom_sector_investor.py
# ---------------------------------------------------------
# - Kiwoom REST (ka10051 /api/dostk/sect) 업종별 투자자 수급 조회
# - snapshot에 sector_investor 필드 추가
# - 실행 시: SNAPSHOT_DIR/YYYY-MM-DD.json 덮어쓰기
# =========================================================

from __future__ import annotations

from typing import Dict, Any, List
from pathlib import Path
import datetime as dt
import json

from config import SNAPSHOT_DIR, get_run_trade_date
import kiwoom_rest_client as kr



def _extract_inds_list(resp: Dict[str, Any]) -> List[Dict[str, Any]]:
    """ka10051 응답에서 inds_netprps 리스트만 안전하게 추출."""
    inds_list = resp.get("inds_netprps", [])
    if not isinstance(inds_list, list):
        print("[WARN] 응답 필드 inds_netprps가 리스트 형태가 아닙니다.")
        return []
    return inds_list


def attach_sector_investor_to_snapshot(
    snapshot: Dict[str, Any],
    base_date: dt.date,
) -> Dict[str, Any]:
    """
    키움 REST에서 업종별 투자자 수급을 가져와 snapshot에 추가한다.

    최종 구조(스냅샷 내부):
        snapshot["sector_investor"] = {
          "date": "2025-12-01",          # ISO 형식
          "base_dt": "20251201",        # YYYYMMDD (키움 TR 기준일)
          "markets": {
            "KOSPI": [...],             # ka10051(mrkt_tp=0)의 inds_netprps 리스트
            "KOSDAQ": [...],            # ka10051(mrkt_tp=1)의 inds_netprps 리스트
          }
        }

    여기서는 "시장별 원시 응답"까지만 담당.
    실제 사용하는 쪽(sector_investor_chart.py, sector_summary_gen.py)에서
    is_industry_sector(...)로 업종 필터를 걸고, 수치 파싱/정렬을 수행한다.
    """
    base_dt_yyyymmdd = base_date.strftime("%Y%m%d")

    print(f"[INFO] 업종별 투자자 수급 조회 시작 (base_dt={base_dt_yyyymmdd})")

    markets: Dict[str, List[Dict[str, Any]]] = {
        "KOSPI": [],
        "KOSDAQ": [],
    }

    # -----------------------------------------------------
    # 1) KOSPI (mrkt_tp="0")
    # -----------------------------------------------------
    try:
        print("[INFO] KOSPI 업종별 투자자 수급 조회 (mrkt_tp=0)")
        resp_kospi = kr.get_sector_investor_chart(
            base_dt_yyyymmdd=base_dt_yyyymmdd,
            mrkt_tp="0",     # 코스피
            amt_qty_tp="0",  # 금액
            stex_tp="3",     # 통합 (요청 예시와 동일하게 유지)
        )
        markets["KOSPI"] = _extract_inds_list(resp_kospi)
        print(f"[INFO] KOSPI inds_netprps 개수: {len(markets['KOSPI'])}")
    except Exception as e:
        print(f"[ERROR] KOSPI 업종별 투자자 수급 조회 실패: {e}")

    # -----------------------------------------------------
    # 2) KOSDAQ (mrkt_tp="1")
    # -----------------------------------------------------
    try:
        print("[INFO] KOSDAQ 업종별 투자자 수급 조회 (mrkt_tp=1)")
        resp_kosdaq = kr.get_sector_investor_chart(
            base_dt_yyyymmdd=base_dt_yyyymmdd,
            mrkt_tp="1",     # 코스닥
            amt_qty_tp="0",  # 금액
            stex_tp="3",     # 통합
        )
        markets["KOSDAQ"] = _extract_inds_list(resp_kosdaq)
        print(f"[INFO] KOSDAQ inds_netprps 개수: {len(markets['KOSDAQ'])}")
    except Exception as e:
        print(f"[ERROR] KOSDAQ 업종별 투자자 수급 조회 실패: {e}")

    snapshot["sector_investor"] = {
        "date": base_date.strftime("%Y-%m-%d"),
        "base_dt": base_dt_yyyymmdd,
        "markets": markets,
    }

    total_cnt = sum(len(v) for v in markets.values())
    print(
        f"[INFO] 업종별 투자자 수급 부착 완료: "
        f"총 {total_cnt}개 레코드 (KOSPI={len(markets['KOSPI'])}, KOSDAQ={len(markets['KOSDAQ'])})"
    )

    return snapshot


# ---------------------------------------------------------
# 단독 실행 (디버그용)
# ---------------------------------------------------------
if __name__ == "__main__":
    target_date = get_run_trade_date()
    iso_date = target_date.strftime("%Y-%m-%d")

    snap_path: Path = SNAPSHOT_DIR / f"{iso_date}.json"
    if not snap_path.exists():
        raise FileNotFoundError(f"스냅샷 파일이 없습니다: {snap_path}")

    print(f"[INFO] 스냅샷 로드: {snap_path}")
    with snap_path.open("r", encoding="utf-8") as f:
        snapshot = json.load(f)

    snapshot = attach_sector_investor_to_snapshot(snapshot, base_date=target_date)

    with snap_path.open("w", encoding="utf-8") as f:
        json.dump(snapshot, f, ensure_ascii=False, indent=2)

    print(f"[INFO] 스냅샷 덮어쓰기 완료: {snap_path}")
