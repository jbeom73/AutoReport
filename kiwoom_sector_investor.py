from typing import Dict, Any, List, Optional

# ---------------------------
# 1) 문자열 → 정수 변환
# ---------------------------
def _parse_signed_int(s: Optional[str]) -> Optional[int]:
    if s is None:
        return None
    s = s.strip()
    if not s:
        return None
    s = s.replace(",", "")
    return int(s)


# ---------------------------
# 2) 이름 정규화
# ---------------------------
def _normalize_name_for_match(name: str) -> str:
    for ch in [" ", "/", "·", ".", "(", ")", "-"]:
        name = name.replace(ch, "")
    return name


# ---------------------------
# 3) ka10051 응답 → 테이블
# ---------------------------
def parse_sector_investor_table(res: Dict[str, Any]) -> List[Dict[str, Any]]:
    rows = res.get("inds_netprps", []) or []
    out: List[Dict[str, Any]] = []

    for r in rows:
        out.append(
            {
                "inds_cd": r.get("inds_cd"),
                "inds_nm": r.get("inds_nm"),
                "individual": _parse_signed_int(r.get("ind_netprps")),
                "foreign": _parse_signed_int(r.get("frgnr_netprps")),
                "institution": _parse_signed_int(r.get("orgn_netprps")),
                "other_corp": _parse_signed_int(r.get("etc_corp_netprps")),
                "unit": "100M_KRW",  # 억 단위
            }
        )
    return out


def _build_flow_map(table: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    m: Dict[str, Dict[str, Any]] = {}
    for row in table:
        nm = row.get("inds_nm")
        if not nm:
            continue
        key = _normalize_name_for_match(nm)
        m[key] = {
            "individual": row["individual"],
            "foreign": row["foreign"],
            "institution": row["institution"],
            "other_corp": row["other_corp"],
            "unit": row["unit"],
        }
    return m


# ---------------------------
# 4) snapshot에 붙이는 메인 함수
# ---------------------------
def attach_sector_investor_to_snapshot(
    snapshot: Dict[str, Any],
    base_dt: Optional[str] = None,
) -> Dict[str, Any]:
    sector_info = snapshot.get("sector") or {}

    # 기준일자
    if base_dt is None:
        base_dt = snapshot.get("date_sector") or sector_info.get("date")
        if not base_dt:
            raise ValueError("snapshot에 date_sector/sector.date 없음")

    base_dt_str = str(base_dt).replace("-", "")  # "2025-11-28" → "20251128"

    # 1) KOSPI, KOSDAQ 각각 조회
    raw_kospi = fetch_sector_investor_once(
        base_dt=base_dt_str,
        market="KOSPI",
        amt_qty_tp="0",
    )
    raw_kosdaq = fetch_sector_investor_once(
        base_dt=base_dt_str,
        market="KOSDAQ",
        amt_qty_tp="0",
    )

    table_kospi = parse_sector_investor_table(raw_kospi)
    table_kosdaq = parse_sector_investor_table(raw_kosdaq)

    flow_map_kospi = _build_flow_map(table_kospi)
    flow_map_kosdaq = _build_flow_map(table_kosdaq)

    # 2) snapshot['sector']['items']에 investor_flow 붙이기
    items = sector_info.get("items") or []
    for item in items:
        name = item.get("name")
        market = (item.get("market") or "").upper()
        if not name or not market:
            continue

        # 코스피/코스닥 접두어 떼고도 한 번 시도
        candidates = [name]
        if name.startswith("코스피 "):
            candidates.append(name.replace("코스피 ", "", 1))
        if name.startswith("코스닥 "):
            candidates.append(name.replace("코스닥 ", "", 1))

        keys = [_normalize_name_for_match(c) for c in candidates]
        flow_map = flow_map_kospi if market == "KOSPI" else flow_map_kosdaq

        flow = None
        for k in keys:
            if k in flow_map:
                flow = flow_map[k]
                break

        if flow:
            item["investor_flow"] = flow

    # 옵션: 메타 정보 하나 더
    snapshot["date_sector_investor"] = sector_info.get("date")

    return snapshot
