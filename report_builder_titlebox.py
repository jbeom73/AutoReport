# report_builder_titlebox.py
from __future__ import annotations

from datetime import date


def build_titlebox_html(iso_date: str) -> str:
    """
    데일리 리포트 상단 히어로 타이틀 박스 HTML
    (기존 publish_daily_report_wp.py 안에 있던 함수 그대로 분리)
    """
    d = date.fromisoformat(iso_date)
    date_str = d.strftime("%Y-%m-%d")  # 예: 2025-11-28

    return f"""
<style>
:root{{
  --mr-brand: #0B2545;
  --mr-accent: #1D4ED8;
  --mr-max: 1100px;
  --mr-pad: 16px;
}}
:where(.entry-content) .mr-hero{{
  max-width: var(--mr-max) !important;
  margin-left: auto !important;
  margin-right: auto !important;
  padding-left: var(--mr-pad) !important;
  padding-right: var(--mr-pad) !important;
  width: 100% !important;
  box-sizing: border-box;
}}
:where(.entry-content) .mr-hero.alignwide,
:where(.entry-content) .mr-hero.alignfull{{
  max-width: var(--mr-max) !important;
}}
.mr-hero{{
  padding: 28px 22px;
  border-radius: 16px;
  background: linear-gradient(90deg, var(--mr-brand), var(--mr-accent));
  color: #fff;
  box-shadow: 0 6px 20px rgba(11,37,69,.12);
}}
.mr-hero h1,
.mr-hero h2{{
  margin:0 0 8px;
  font-size:30px;
  font-weight:800;
  color:#fff;
}}
.mr-hero .mr-sub{{
  margin:0;
  font-size:17px;
  color:rgba(255,255,255,.92);
}}
</style>

<div class="mr-hero mr-daily-titlebox">
  <h2>데일리 한국 증시 시황 정리 ({date_str})</h2>
  <p class="mr-sub">
    지수 등락뿐 아니라 업종·종목별 외국인·기관 수급과 자금 유입·이탈 흐름을
    한 번에 정리한 일간 한국 증시 요약입니다.
  </p>
</div>
""".strip()
