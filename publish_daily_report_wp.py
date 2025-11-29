# publish_daily_report_wp.py
from __future__ import annotations

from typing import Dict, Any, Optional, List
import sys
import json

from config import SNAPSHOT_DIR, REPORT_DIR
from report_builder import build_section1_html
from wp_client import post_to_wordpress


# ============================================
# 1) 스냅샷 / 텍스트 / JSON 로더
# ============================================

def _load_snapshot_for_date(date_str: Optional[str] = None) -> tuple[Dict[str, Any], str]:
    """
    스냅샷 JSON 로드.
    - date_str가 주어지면: SNAPSHOT_DIR/YYYY-MM-DD.json 직접 로드
    - 없으면: SNAPSHOT_DIR에서 가장 최근 파일을 찾아 로드
    반환: (snapshot_dict, iso_date)
    """
    SNAPSHOT_DIR.mkdir(exist_ok=True)

    if date_str:
        path = SNAPSHOT_DIR / f"{date_str}.json"
        if not path.exists():
            raise FileNotFoundError(f"지정한 날짜의 스냅샷이 없습니다: {path}")
        iso_date = date_str
    else:
        json_files = sorted(SNAPSHOT_DIR.glob("*.json"))
        if not json_files:
            raise FileNotFoundError(f"스냅샷 JSON이 없습니다: {SNAPSHOT_DIR}")
        path = json_files[-1]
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
# 2) 텍스트 → HTML 헬퍼 (섹션2)
# ============================================

def _issues_to_html(raw_issues: str) -> str:
    """
    '2. 데일리 증시 이슈' 텍스트를
    h4(제목) + p(설명) 형태의 HTML로 변환.
    """
    if not raw_issues:
        return ""

    text = raw_issues.replace("\r\n", "\n").strip()
    if not text:
        return ""

    lines = text.split("\n")
    if lines and lines[0].strip().startswith("2. 데일리 증시 이슈"):
        lines = lines[1:]

    html_parts: list[str] = []
    current_para_lines: list[str] = []

    def flush_para():
        nonlocal current_para_lines, html_parts
        if current_para_lines:
            html_parts.append(
                "<p>" + "<br>".join(current_para_lines) + "</p>"
            )
            current_para_lines = []

    for line in lines:
        s = line.strip()
        if not s:
            flush_para()
            continue

        if s.startswith("* ") or s.startswith("- "):
            flush_para()
            title = s[2:].strip()
            if title.startswith("**") and title.endswith("**"):
                title = title[2:-2].strip()
            html_parts.append(f"<h4>{title}</h4>")
        else:
            current_para_lines.append(s)

    flush_para()
    return "\n".join(html_parts)


def _plain_text_to_html(raw_text: str, strip_heading_prefix: str | None = None) -> str:
    """
    일반 텍스트를 <p>/<br> 기반 HTML로 변환.
    """
    if not raw_text:
        return ""

    text = raw_text.replace("\r\n", "\n").strip()
    if not text:
        return ""

    lines = text.split("\n")
    if strip_heading_prefix and lines:
        first = lines[0].strip()
        if first.startswith(strip_heading_prefix):
            lines = lines[1:]

    text = "\n".join(lines).strip()
    if not text:
        return ""

    blocks = [b.strip() for b in text.split("\n\n") if b.strip()]
    html_paras = [f"<p>{b.replace('\n', '<br>')}</p>" for b in blocks]

    return "\n".join(html_paras)


# ============================================
# 3) 섹션별 HTML 빌더 (2번, 3번)
# ============================================

def build_section2_html(issues_text: str) -> str:
    """
    2. 데일리 증시 이슈 섹션 HTML 구성
    - 제목: <h2 class="mr-h2">
    - 본문: h4 + p 구조
    """
    body_html = _issues_to_html(issues_text)

    section2_html = f"""
<section class="mr-daily-wrap section2">
  <h2 class="mr-h2">2. 데일리 증시 이슈</h2>
  <div class="mr-daily-issues">
    {body_html}
  </div>
</section>
""".strip()
    return section2_html


def _extract_pair(
        top_data: Dict[str, Any],
        market: str,
        investor: str,
        top_n: int = 10,
) -> tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    JSON에서 (매수 top N, 매도 top N) 리스트 추출.
    """
    m = top_data.get(market, {})
    inv = m.get(investor, {})

    if not isinstance(inv, dict):
        return [], []

    buy = (
            inv.get("buy")
            or inv.get("top_buy")
            or []
    )
    sell = (
            inv.get("sell")
            or inv.get("top_sell")
            or []
    )

    if not isinstance(buy, list):
        buy = []
    if not isinstance(sell, list):
        sell = []

    buy = buy[:top_n]
    sell = sell[:top_n]

    return buy, sell


def _fmt_uk(amount: float | int | None) -> str:
    """
    원 단위 금액을 '억 원' 단위 문자열로 변환.
    """
    try:
        v = float(amount)
    except (TypeError, ValueError):
        return "0.0"
    return f"{v / 1e8:.1f}"


def _build_topnetbuy_table_block(
        title: str,
        buy_list: List[Dict[str, Any]],
        sell_list: List[Dict[str, Any]],
) -> str:
    """
    섹션3에서 사용하는 하나의 테이블 블록 (제목 + 표)
    워드프레스 호환성을 위해 <style> 태그 대신 인라인 style 속성 사용
    """

    # 1. 스타일 정의 (문자열)
    # 테이블 전체
    style_table = (
        "width: 100%; "
        "border-collapse: separate; "
        "border-spacing: 0; "
        "table-layout: fixed; "
        "text-align: center; "
        "border: 1.5px solid #d0d7de; "
        "border-radius: 12px; "
        "overflow: hidden; "
        "background: #fff; "
        "font-size: 16px; "
        "margin-bottom: 20px;"
    )

    # 헤더 (Th)
    style_th = (
        "background: #f6f8fa; "
        "font-weight: 700; "
        "padding: 8px 6px; "
        "border-bottom: 1px solid #d0d7de; "
        "word-break: keep-all;"
    )

    # 일반 셀 (Td) - 기본
    style_td_base = (
        "padding: 8px 6px; "
        "border-bottom: 1px solid #eef1f4; "
        "word-break: break-all;"
    )

    # 마지막 행 셀 (Td) - 밑줄 제거
    style_td_last = (
        "padding: 8px 6px; "
        "border-bottom: none; "
        "word-break: break-all;"
    )

    # 세로 구분선 (Right Border)
    style_border_right = "border-right: 1px solid #d0d7de;"

    # 2. 행(Row) 생성
    rows: List[str] = []

    # 1위부터 10위까지 루프
    for rank in range(1, 11):
        buy = buy_list[rank - 1] if rank - 1 < len(buy_list) else {}
        sell = sell_list[rank - 1] if rank - 1 < len(sell_list) else {}

        b_name = buy.get("name") or "-"
        b_amt = _fmt_uk(buy.get("amount") or 0.0)
        s_name = sell.get("name") or "-"
        s_amt = _fmt_uk(sell.get("amount") or 0.0)

        # 마지막 행(10위)인지 확인하여 스타일 결정
        is_last = (rank == 10)
        td_style = style_td_last if is_last else style_td_base

        rows.append("<tr>")
        # 1. 순위 (우측 선)
        rows.append(f'<td style="{td_style} {style_border_right}">{rank}</td>')
        # 2. 순매수 종목
        rows.append(f'<td style="{td_style}">{b_name}</td>')
        # 3. 순매수 금액 (우측 선)
        rows.append(f'<td style="{td_style} {style_border_right}">{b_amt}</td>')
        # 4. 순매도 종목
        rows.append(f'<td style="{td_style}">{s_name}</td>')
        # 5. 순매도 금액
        rows.append(f'<td style="{td_style}">{s_amt}</td>')
        rows.append("</tr>")

    # 3. 테이블 HTML 조립
    table_html = f"""
  <h3 style="margin-top: 30px; margin-bottom: 10px;">{title}</h3>
  <table style="{style_table}">
    <colgroup>
      <col style="width:10%">
      <col style="width:25%">
      <col style="width:20%">
      <col style="width:25%">
      <col style="width:20%">
    </colgroup>
    <thead>
      <tr>
        <th rowspan="2" style="{style_th} {style_border_right}">순위</th>
        <th colspan="2" style="{style_th} {style_border_right}">순매수</th>
        <th colspan="2" style="{style_th}">순매도</th>
      </tr>
      <tr>
        <th style="{style_th}">종목</th>
        <th style="{style_th} {style_border_right}">거래대금(억원)</th>
        <th style="{style_th}">종목</th>
        <th style="{style_th}">거래대금(억원)</th>
      </tr>
    </thead>
    <tbody>
      {''.join(rows)}
    </tbody>
  </table>
""".rstrip()
    return table_html


def build_section3_html(top_data: Dict[str, Any]) -> str:
    """
    3. 데일리 외국인·기관 매매 상위 종목 섹션 HTML
    - JSON 기반 테이블 4개(KOSPI/KOSDAQ · 외국인/기관)
    - 인라인 스타일이 적용된 _build_topnetbuy_table_block 호출
    """
    if not top_data:
        # JSON 없으면 예전 텍스트용 안내만 간단히 출력
        fallback = "<p>※ top_netbuy 데이터가 없어 표를 생성하지 못했습니다.</p>"
        return f"""
<section class="mr-daily-wrap section3">
  <h2 class="mr-h2">3. 데일리 외국인·기관 매매 상위 종목</h2>
  {fallback}
</section>
""".strip()

    # 각 조합별 데이터 추출
    kospi_foreign_buy, kospi_foreign_sell = _extract_pair(top_data, "KOSPI", "foreign")
    kospi_inst_buy, kospi_inst_sell = _extract_pair(top_data, "KOSPI", "institution")
    kosdaq_foreign_buy, kosdaq_foreign_sell = _extract_pair(top_data, "KOSDAQ", "foreign")
    kosdaq_inst_buy, kosdaq_inst_sell = _extract_pair(top_data, "KOSDAQ", "institution")

    block1 = _build_topnetbuy_table_block(
        "3-1. KOSPI 외국인 매매 종목",
        kospi_foreign_buy,
        kospi_foreign_sell,
    )
    block2 = _build_topnetbuy_table_block(
        "3-2. KOSPI 기관 매매 종목",
        kospi_inst_buy,
        kospi_inst_sell,
    )
    block3 = _build_topnetbuy_table_block(
        "3-3. KOSDAQ 외국인 매매 종목",
        kosdaq_foreign_buy,
        kosdaq_foreign_sell,
    )
    block4 = _build_topnetbuy_table_block(
        "3-4. KOSDAQ 기관 매매 종목",
        kosdaq_inst_buy,
        kosdaq_inst_sell,
    )

    section3_html = f"""
<section class="mr-daily-wrap section3">
  <h2 class="mr-h2">3. 데일리 외국인·기관 매매 상위 종목</h2>
  <p style="color: #666; font-size: 14px; margin-bottom: 20px;">단위: 억 원 (pykrx 일별 통계 기준, 현물 / 순매수·순매도 거래대금)</p>
  {block1}
  {block2}
  {block3}
  {block4}
</section>
""".strip()

    return section3_html


# ============================================
# 4) 전체 본문 HTML 빌더
# ============================================

def build_daily_post_html(
        snapshot: Dict[str, Any],
        comment_text: str,
        issues_text: str,
        top_netbuy_data: Dict[str, Any],
) -> str:
    """
    워드프레스에 올릴 최종 본문 HTML 구성.

    구성:
      1. 오늘 한국 증시 마감 요약  → report_builder.build_section1_html 사용
      2. 데일리 증시 이슈          → h4 + p 구조
      3. 데일리 외국인·기관 매매 상위 종목 → JSON 기반 테이블 4개
    """
    section1_html = build_section1_html(snapshot, comment_text)
    section2_html = build_section2_html(issues_text)
    section3_html = build_section3_html(top_netbuy_data)

    parts = [
        section1_html,  # 이미 <div class="mr-daily-page"> 포함
        section2_html,
        section3_html,
    ]
    return "\n\n".join(parts)


# ============================================
# 5) 엔트리 포인트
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
    print("[2] 섹션 텍스트 로드 완료 (1_comment / 2_issues)")

    # 3) top_netbuy JSON 로드
    top_netbuy_data = _load_top_netbuy_json(iso_date)

    # 4) 워드프레스용 전체 HTML 본문 구성
    content_html = build_daily_post_html(
        snapshot=snapshot,
        comment_text=comment,
        issues_text=issues,
        top_netbuy_data=top_netbuy_data,
    )
    print("[3] HTML 본문 빌드 완료")

    # 5) 워드프레스 업로드
    title = f"{iso_date} 데일리 한국 증시 요약"
    slug = f"{iso_date}-korea-stock-daily-summary"

    print(f"[4] 워드프레스 업로드 시도 → title='{title}', slug='{slug}'")
    result = post_to_wordpress(
        title=title,
        content=content_html,
        slug=slug,
        status="draft",  # 처음엔 draft, 확인 후 publish
    )

    print(
        f"[5] 워드프레스 응답: "
        f"status={result.get('status')}, id={result.get('id')}, link={result.get('link')}"
    )
    print("✅ publish_daily_report_wp.py 실행 완료")


if __name__ == "__main__":
    main()