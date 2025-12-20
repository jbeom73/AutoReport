# report_builder_section_5.py
from __future__ import annotations

from typing import Any
from datetime import date
from pathlib import Path

from config import REPORT_DIR
from wp_client import upload_media


def build_section5_html(deposit_text: str, d: date) -> str:
    """
    5. 증시 자금 동향 섹션 HTML
    """
    text = (deposit_text or "").replace("\r\n", "\n").strip()
    lines = [ln.strip() for ln in text.split("\n") if ln.strip()] if text else []

    if lines:
        date_line = lines[0]
        items = lines[1:]
        date_html = f'<h4 style="font-size:18px; margin:10px 0 6px 0;">{date_line}</h4>'
        if items:
            li_html = "".join(
                f'<li style="margin-bottom:4px;">{ln}</li>' for ln in items
            )
            list_html = (
                f'<ul style="font-size:18px; margin:0 0 16px 1.2em; padding-left:0;">'
                f"{li_html}</ul>"
            )
        else:
            list_html = ""
        body_html = date_html + "\n" + list_html
    else:
        body_html = (
            '<p style="font-size:16px; color:#666;">'
            '예탁금·신용 잔고 데이터가 아직 준비되지 않았습니다.'
            '</p>'
        )

    # 그래프 이미지 업로드
    out_dir = Path(REPORT_DIR).parent / "out"
    img_local = out_dir / "liquidity_deposit_credit.png"

    figure_html = ""
    if img_local.exists():
        img_url = upload_media(
            str(img_local),
            title=f"{d} 증시 자금 동향 (고객 예탁금·신용 잔고)",
            alt_text=f"{d} 고객 예탁금·신용 잔고 추이",
        )
        figure_html = f"""
  <figure class="mr-figure" style="text-align:center;">
    <img src="{img_url}" alt="고객 예탁금·신용 잔고 추이 그래프">
    <figcaption style="margin-top:6px; font-size:14px; line-height:1.5; text-align:center;">
      고객 예탁금·신용 잔고 추이
    </figcaption>
  </figure>
""".rstrip()
    else:
        print(f"[WARN] 증시 자금 동향 그래프 파일이 없습니다: {img_local}")

    section5_html = f"""
<section class="mr-daily-wrap section5">
  <h2 class="mr-h2">5. 증시 자금 동향</h2>
  <div class="mr-daily-liquidity">
    {body_html}
  </div>
  {figure_html}
</section>
""".strip()

    return section5_html
