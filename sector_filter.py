# sector_filter.py
from __future__ import annotations

from typing import Dict, Any, List

EXCLUDE_KEYWORDS = [
    # KOSPI 지수/스타일
    "코스피 200",
    "코스피 대형주",
    "코스피 중형주",
    "코스피 소형주",
    "코스피 50",
    "코스피 100",
    "코스피 200 비중상한",
    "코스피200제외 코스피지수",
    "코스피 200 헬스케어",
    "코스피 200 정보기술",
    "코스피 200 에너지/화학",
    "코스피 200 산업재",
    "코스피 200 경기소비재",
    "코스피 200 생활소비재",
    "코스피 200 경기방어소비재",

    # KOSDAQ 지수/스타일
    "코스닥 150",
    "코스닥 대형주",
    "코스닥 중형주",
    "코스닥 소형주",
    "코스닥 우량기업부",
    "코스닥 중견기업부",
    "코스닥 벤처기업부",
    "코스닥 기술성장기업부",
    "코스닥 글로벌",

    # 대표지수 자체
    "코스피",
    "코스닥",

    # 너무 넓은 분류
    "제조",
    "기타제조",

    # -----------------------------
    # [ADD] 키움 sector_investor 전용 명칭
    # -----------------------------
    "종합(KOSPI)",        # 코스피 종합
    "종합(KOSDAQ)",       # 코스닥 종합
    "KOSDAQ 100",
    "KOSDAQ MID 300",
    "KOSDAQ SMALL",
    "코스닥 우량기업",     # inds_nm 원본 (정규화하면 '코스닥 우량기업부')
    "코스닥 벤처기업",     # 정규화: '코스닥 벤처기업부'
    "코스닥 중견기업",     # 정규화: '코스닥 중견기업부'
    "코스닥 신성장기업",   # 정규화: '코스닥 기술성장기업부'
    "KOSDAQ 150",
    "코스닥글로벌지수",     # 정규화: '코스닥 글로벌'
    "대형주",
    "중형주",
    "소형주",
]

def is_industry_sector(name: str) -> bool:
    for kw in EXCLUDE_KEYWORDS:
        if kw in name:
            return False
    return True


def build_sector_summary(
    sector_items: List[Dict[str, Any]],
    top_n: int = 3,
) -> Dict[str, Any]:
    filtered = [it for it in sector_items if is_industry_sector(it["name"])]
    if not filtered:
        filtered = list(sector_items)

    sorted_items = sorted(filtered, key=lambda x: x["change_rate"], reverse=True)
    top_up = sorted_items[:top_n]
    top_down = sorted_items[-top_n:][::-1]

    return {
        "items": filtered,
        "top_up": top_up,
        "top_down": top_down,
    }


def apply_sector_filter_to_snapshot(
    snapshot: Dict[str, Any],
    top_n: int = 3,
) -> Dict[str, Any]:
    sector_block = snapshot.get("sector") or {}
    items = sector_block.get("items") or []
    if not items:
        return snapshot

    date = sector_block.get("date")
    summary = build_sector_summary(items, top_n=top_n)

    snapshot["sector"] = {
        "date": date,
        "items": summary["items"],
        "top_up": summary["top_up"],
        "top_down": summary["top_down"],
    }
    return snapshot
