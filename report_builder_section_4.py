# report_builder_section_4.py
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Any
from html import escape
from pathlib import Path
from datetime import date
import os

from config import REPORT_DIR
from wp_client import upload_media   # ← 이 형태로

# ---------------------------------------------------------
# 1) 데이터 구조
# ---------------------------------------------------------
@dataclass
class SectorFlow:
    flow: str = ""
    comment: str = ""


SECTOR_KEYS = (
    "KOSPI-외국인",
    "KOSPI-기관",
    "KOSDAQ-외국인",
    "KOSDAQ-기관",
)


# ---------------------------------------------------------
# 2) LLM 텍스트 파서
# ---------------------------------------------------------
def parse_sector_summary_text(raw: str) -> Dict[str, SectorFlow]:
    """
    LLM 응답 예:

    KOSPI-외국인
    - 수급: ...
    - 코멘트: ...

    KOSPI-기관
    - 수급: ...
    - 코멘트: ...
    ...
    """
    parsed = {k: SectorFlow() for k in SECTOR_KEYS}
    lines = [x.strip() for x in raw.splitlines() if x.strip()]
    current = None

    for line in lines:
        # 섹션 헤더 (KOSPI-외국인 등)
        if line in SECTOR_KEYS:
            current = line
            continue

        if not current:
            continue

        if line.startswith("- 수급"):
            parsed[current].flow = line.replace("- 수급:", "").strip()
        elif line.startswith("- 코멘트"):
            parsed[current].comment = line.replace("- 코멘트:", "").strip()

    return parsed


# ---------------------------------------------------------
# 3) 섹션4 HTML 빌더
# ---------------------------------------------------------
def build_section4_html(snapshot: Dict[str, Any], iso_date: str) -> str:
    """
    4. 업종별 외국인·기관 수급 동향 섹션

    - out/sector_foreign_inst_top3_kospi.png
    - out/sector_foreign_inst_top3_kosdaq.png

    + LLM 텍스트 요약 (YYYY-MM-DD_4_sector_summary.txt)
    """
    d = date.fromisoformat(iso_date)

    # 1) 그래프 PNG 로컬 경로 → WP 업로드 → URL
    out_dir = Path(REPORT_DIR).parent / "out"
    kospi_img_local = out_dir / f"sector_foreign_inst_top3_kospi_{iso_date}.png"
    kosdaq_img_local = out_dir / f"sector_foreign_inst_top3_kosdaq_{iso_date}.png"

    kospi_img_url = ""
    kosdaq_img_url = ""

    if kospi_img_local.exists():
        kospi_img_url = upload_media(
            str(kospi_img_local),
            title=f"{d} 외국인·기관 순매수/순매도 상위 업종 (KOSPI)",
            alt_text=f"{d} 외국인·기관 순매수/순매도 상위 업종 (KOSPI)",
        )
    else:
        print(f"[WARN] KOSPI 업종 수급 그래프 파일이 없습니다: {kospi_img_local}")

    if kosdaq_img_local.exists():
        kosdaq_img_url = upload_media(
            str(kosdaq_img_local),
            title=f"{d} 외국인·기관 순매수/순매도 상위 업종 (KOSDAQ)",
            alt_text=f"{d} 외국인·기관 순매수/순매도 상위 업종 (KOSDAQ)",
        )
    else:
        print(f"[WARN] KOSDAQ 업종 수급 그래프 파일이 없습니다: {kosdaq_img_local}")

    # 2) LLM 요약 텍스트 로드
    txt_path = os.path.join(REPORT_DIR, f"{iso_date}_4_sector_summary.txt")
    if not os.path.exists(txt_path):
        print(f"[WARN] 섹터 요약 텍스트가 없습니다: {txt_path}")
        return (
            '<section class="mr-daily-wrap section4 mr-section mr-section--sector-flow" style="padding-right:16px;">'    
            '<h2 class="mr-h2">3. 업종별 외국인·기관 수급 동향</h2>'
            '<p>업종별 수급 요약 텍스트가 준비되지 않았습니다.</p>'
            '</section>'
        )

    with open(txt_path, "r", encoding="utf-8") as f:
        raw = f.read().strip()

    parsed = parse_sector_summary_text(raw)

    # 3) 코스피 / 코스닥 블록 템플릿
    def render_block(title: str, market: str) -> str:
        kf = f"{market}-외국인"
        ki = f"{market}-기관"

        f_flow = escape(parsed[kf].flow)
        f_comment = escape(parsed[kf].comment)
        i_flow = escape(parsed[ki].flow)
        i_comment = escape(parsed[ki].comment)

        if market == "KOSPI":
            img_url = kospi_img_url
            caption = "KOSPI 업종별 외국인·기관 순매수·순매도 상위 3개 업종"
        else:
            img_url = kosdaq_img_url
            caption = "KOSDAQ 업종별 외국인·기관 순매수·순매도 상위 3개 업종"

        # 이미지가 없어도 텍스트 블록은 그대로 노출
        figure_html = ""
        if img_url:
            figure_html = f"""
          <figure class="mr-figure mr-sector-figure">
            <img src="{img_url}" alt="{caption}">
            <figcaption>{caption}</figcaption>
          </figure>
            """.rstrip()

        return f"""
        <div class="mr-sector-block mr-sector-block--{market.lower()}">

          <div class="mr-sector-text">
            <h3 class="mr-sector-title">{title}</h3>

            <ul class="mr-sector-list">
              <li class="mr-sector-item">
                <strong class="mr-sector-label">{market}-외국인</strong>
                <p class="mr-sector-line"><span class="mr-tag">수급</span> {f_flow}</p>
                <p class="mr-sector-line"><span class="mr-tag">코멘트</span> {f_comment}</p>
              </li>

              <li class="mr-sector-item">
                <strong class="mr-sector-label">{market}-기관</strong>
                <p class="mr-sector-line"><span class="mr-tag">수급</span> {i_flow}</p>
                <p class="mr-sector-line"><span class="mr-tag">코멘트</span> {i_comment}</p>
              </li>
            </ul>
          </div>

          {figure_html}

        </div>
        """.rstrip()

    # 4) 최종 섹션 HTML
    html = f"""
    <section class="mr-daily-wrap section4 mr-section mr-section--sector-flow">
      <h2 class="mr-h2">3. 업종별 외국인·기관 수급 동향</h2>

      {render_block("코스피 업종 수급 요약", "KOSPI")}

      {render_block("코스닥 업종 수급 요약", "KOSDAQ")}
    </section>
    """.strip()


    return html
