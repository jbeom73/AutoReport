# publish_daily_report_wp.py
from __future__ import annotations

from typing import Dict, Any, Optional
import sys
import json
from pathlib import Path
from datetime import date

from config import SNAPSHOT_DIR, REPORT_DIR
from wp_client import post_to_wordpress

# 🔹 섹션/타이틀/광고 빌더는 전부 별도 모듈로 분리
from report_builder_titlebox import build_titlebox_html
from report_builder_section_1 import build_section1_html
from report_builder_section_2 import build_section2_html
from report_builder_section_3 import build_section3_html
from report_builder_section_4 import build_section4_html
from report_builder_section_5 import build_section5_html
from ad_blocks import build_ad_block


# ============================================
# 1) 스냅샷 / 텍스트 / JSON 로더
# ============================================

def _load_snapshot_for_date(date_str: Optional[str] = None) -> tuple[Dict[str, Any], str]:
    """
    스냅샷 JSON 로드.
    - date_str가 주어지면: SNAPSHOT_DIR/YYYY-MM-DD.json 직접 로드
    - 없으면: SNAPSHOT_DIR에서 파일명(스템)이 'YYYY-MM-DD'인 것만 골라
      가장 최근 파일을 로드
    반환: (snapshot_dict, iso_date)
    """
    SNAPSHOT_DIR.mkdir(exist_ok=True)

    if date_str:
        path = SNAPSHOT_DIR / f"{date_str}.json"
        if not path.exists():
            raise FileNotFoundError(f"지정한 날짜의 스냅샷이 없습니다: {path}")
        iso_date = date_str
    else:
        # 폴더 내 JSON 중에서 파일명이 날짜형식(YYYY-MM-DD)인 것만 필터링
        json_files = sorted(SNAPSHOT_DIR.glob("*.json"))
        date_files: list[Path] = []
        for p in json_files:
            try:
                # 파일명(stem)이 날짜 형식인지 검사
                date.fromisoformat(p.stem)
                date_files.append(p)
            except ValueError:
                # liquidity_daily.json 같은 비-날짜 파일은 스킵
                continue

        if not date_files:
            raise FileNotFoundError(
                f"날짜 형식(YYYY-MM-DD)의 스냅샷 JSON이 없습니다: {SNAPSHOT_DIR}"
            )

        path = date_files[-1]
        iso_date = path.stem  # "YYYY-MM-DD"

    with path.open("r", encoding="utf-8") as f:
        snapshot = json.load(f)

    print(f"[1] 스냅샷 로드 완료 → {path}")
    return snapshot, iso_date


def _load_section_text(date_str: str, suffix: str) -> str:
    """
    daily_reports 폴더에서 섹션별 텍스트 파일 읽기.
    예) suffix="1_comment" → YYYY-MM-DD_1_comment.txt
    """
    REPORT_DIR.mkdir(exist_ok=True)
    path = REPORT_DIR / f"{date_str}_{suffix}.txt"
    if not path.exists():
        print(f"[WARN] 섹션 텍스트가 없습니다: {path}")
        return ""
    text = path.read_text(encoding="utf-8")
    print(f"[2] 섹션 텍스트 로드 ({suffix}) → {path}")
    return text


def _load_top_netbuy_json(date_str: str) -> Dict[str, Any]:
    """
    3. 데일리 외인·기관 매매용 JSON 로드
    파일명: YYYY-MM-DD_3_top_netbuy.json
    """
    REPORT_DIR.mkdir(exist_ok=True)
    path = REPORT_DIR / f"{date_str}_3_top_netbuy.json"
    if not path.exists():
        print(f"[WARN] top_netbuy JSON이 없습니다: {path}")
        return {}

    with path.open("r", encoding="utf-8") as f:
        data = json.load(f)

    print(f"[2-3] top_netbuy JSON 로드 완료 → {path}")
    return data


# ============================================
# 2) 전체 본문 HTML 빌더 (섹션 조립만 담당)
# ============================================

def build_daily_post_html(
    snapshot: Dict[str, Any],
    iso_date: str,
    comment_text: str,
    issues_text: str,
    top_netbuy_data: Dict[str, Any],
    deposit_credit_text: str,
) -> str:
    """
    워드프레스에 올릴 최종 본문 HTML 구성.

    구성:
      - 타이틀 박스  → build_titlebox_html
      - 1. 오늘 한국 증시 마감 요약         → build_section1_html
      - 2. 데일리 증시 이슈                 → build_section2_html
      - (광고 블럭)
      - 4. 업종별 외국인·기관 수급 동향      → build_section4_html
      - (광고 블럭)
      - 3. 데일리 외국인·기관 매매 상위 종목 → build_section3_html (섹션 내부 중간 광고 포함)
      - (광고 블럭)
      - 5. 증시 자금 동향 (예탁금·신용 + 그래프) → build_section5_html
    """
    d = date.fromisoformat(iso_date)

    # 상단 타이틀
    titlebox_html = build_titlebox_html(iso_date)

    # 섹션별 HTML (각각 전담 파일에서 가져옴)
    section1_html = build_section1_html(snapshot, comment_text, iso_date)
    section2_html = build_section2_html(issues_text)
    section3_html = build_section3_html(top_netbuy_data)
    section4_html = build_section4_html(snapshot, iso_date)
    section5_html = build_section5_html(deposit_credit_text, d)

    # 인아티클 광고 블록 (공통 하나 만들어 재사용)
    ad_block_html = build_ad_block()

    parts: list[str] = [
        titlebox_html,
        section1_html,
        section2_html,
        ad_block_html,
        section4_html,
        ad_block_html,
        section3_html,
        ad_block_html,
        section5_html,
    ]

    # 비어있는 섹션은 자동으로 제거
    return "\n\n".join(p for p in parts if p and p.strip())


# ============================================
# 3) 엔트리 포인트
# ============================================

def main():
    cli_date: Optional[str] = sys.argv[1] if len(sys.argv) > 1 else None

    print("=== [WP] 데일리 리포트 게시 스크립트 시작 ===")
    if cli_date:
        print(f"[0] CLI 인자 날짜: {cli_date}")
    else:
        print("[0] CLI 인자 없음 → 최신 스냅샷 사용")

    # 1) 스냅샷 JSON 로드
    snapshot, iso_date = _load_snapshot_for_date(cli_date)
    print(f"[1] 스냅샷 로드 완료 → 기준일: {iso_date}")

    # 2) 섹션별 텍스트 로드
    comment = _load_section_text(iso_date, "1_comment")
    issues = _load_section_text(iso_date, "2_issues")
    deposit_credit = _load_section_text(iso_date, "5_deposit_credit")
    print("[2] 섹션 텍스트 로드 완료 (1_comment / 2_issues / 5_deposit_credit)")

    # 3) top_netbuy JSON 로드
    top_netbuy_data = _load_top_netbuy_json(iso_date)

    # 4) 워드프레스용 전체 HTML 본문 구성
    content_html = build_daily_post_html(
        snapshot=snapshot,
        iso_date=iso_date,
        comment_text=comment,
        issues_text=issues,
        top_netbuy_data=top_netbuy_data,
        deposit_credit_text=deposit_credit,
    )
    print("[3] HTML 본문 빌드 완료")

    # 5) 워드프레스 업로드
    title = "데일리 한국 증시 마감 시황 · 오늘 외국인·기관 순매수 상위 종목"
    slug = "korea-stock-daily-summary"   # 고정 슬러그 (매일 덮어쓰기)

    print(f"[4] 워드프레스 업로드 시도 → title='{title}', slug='{slug}'")
    result = post_to_wordpress(
        title=title,
        content=content_html,
        slug=slug,
        status="publish",
        overwrite=True,   # 슬러그 동일 페이지 덮어쓰기
        post_type="page", # 페이지로 발행 ("post"로 바꾸면 글)
    )

    print(
        f"[5] 워드프레스 응답: "
        f"status={result.get('status')}, id={result.get('id')}, link={result.get('link')}"
    )
    print("✅ publish_daily_report_wp.py 실행 완료")


if __name__ == "__main__":
    main()
