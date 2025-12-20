# report_builder_section_1.py
from __future__ import annotations

from typing import Dict, Any
from utils import to_uk


def build_section1_html(snapshot: Dict[str, Any], comment_text: str, iso_date: str) -> str:
    """
    1. 오늘 한국 증시 마감 요약
    - 왼쪽: 주요 지수 마감
    - 오른쪽: 외국인·기관 수급 동향 (억 원)
    - 하단: 지수·업종 흐름 요약 (텍스트 코멘트)
    """

    index_block = snapshot.get("index", {}) or {}
    flow_block = snapshot.get("flow", {}) or {}

    # -------------------------------
    # 1) 지수 숫자 포맷팅
    # -------------------------------
    def _fmt_index_line(idx: Dict[str, Any]) -> Dict[str, str]:
        if not idx:
            return {
                "close": "-",
                "chg": "-",
                "rate": "-",
                "cls_chg": "",
                "cls_rate": "",
            }

        try:
            close_val = float(idx.get("close", 0.0))
            ch = float(idx.get("change", 0.0))
            ch_rate = float(idx.get("change_rate", 0.0))
        except (TypeError, ValueError):
            return {
                "close": "-",
                "chg": "-",
                "rate": "-",
                "cls_chg": "",
                "cls_rate": "",
            }

        # 지수: 소수 1자리
        close_str = f"{close_val:,.1f}"

        # 상승/하락 방향 및 클래스
        if ch > 0:
            sign = "+"
            css_cls = "mr-up"
        elif ch < 0:
            sign = "-"
            css_cls = "mr-down"
        else:
            sign = ""
            css_cls = ""

        ch_abs = abs(ch)
        rate_abs = abs(ch_rate)

        if sign:
            ch_str = f"{sign}{ch_abs:,.1f}"
            rate_str = f"{sign}{rate_abs:.1f}"
        else:
            ch_str = f"{ch_abs:,.1f}"
            rate_str = f"{rate_abs:.1f}"

        return {
            "close": close_str,
            "chg": ch_str,
            "rate": rate_str,
            "cls_chg": css_cls,
            "cls_rate": css_cls,
        }

    kospi_line = _fmt_index_line(index_block.get("KOSPI") or {})
    kosdaq_line = _fmt_index_line(index_block.get("KOSDAQ") or {})

    # -------------------------------
    # 2) 수급 숫자 포맷팅 (억 원 단위)
    # -------------------------------
    def _fmt_net_cell(raw: Any) -> Dict[str, str]:
        """원 단위 net 값을 받아 억 원 문자열/색상 클래스 리턴"""
        try:
            net_raw = float(raw or 0.0)
        except (TypeError, ValueError):
            net_raw = 0.0

        uk = to_uk(net_raw)

        if uk > 0:
            text = f"+{uk:,.0f}"
            css_cls = "mr-up"
        elif uk < 0:
            text = f"{uk:,.0f}"
            css_cls = "mr-down"
        else:
            text = "0"
            css_cls = ""

        return {"text": text, "cls": css_cls}

    flow_k = flow_block.get("KOSPI") or {}
    flow_q = flow_block.get("KOSDAQ") or {}

    k_foreign = _fmt_net_cell(flow_k.get("foreign"))
    k_inst    = _fmt_net_cell(flow_k.get("institution"))
    q_foreign = _fmt_net_cell(flow_q.get("foreign"))
    q_inst    = _fmt_net_cell(flow_q.get("institution"))

    # -------------------------------
    # 3) 코멘트 HTML 변환
    # -------------------------------
    comment_text = (comment_text or "").strip()
    if comment_text:
        paragraphs = [
            f"<p>{line.strip()}</p>"
            for line in comment_text.split("\n")
            if line.strip()
        ]
        comment_html = "\n".join(paragraphs)
    else:
        comment_html = "<p>오늘 장에 대한 별도 코멘트가 없습니다.</p>"

    # -------------------------------
    # 4) 최종 HTML
    # -------------------------------
    html = f"""
<section class="mr-daily-wrap section1">
 <h2 class="mr-h2">1. {iso_date} 한국 증시 마감 요약</h2>

  <div class="mr-daily-grid">
    <!-- 왼쪽: 주요 지수 마감 -->
    <div class="mr-table-box">
      <h3 class="mr-table-title">주요 지수 마감</h3>
      <table class="mr-daily-table mr-daily-table--index">
        <thead>
          <tr>
            <th scope="col">구분</th>
            <th scope="col">지수</th>
            <th scope="col">등락 (pt)</th>
            <th scope="col" class="mr-no-wrap">등락률 (%)</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <td>KOSPI</td>
            <td>{kospi_line['close']}</td>
            <td class="{kospi_line['cls_chg']}">{kospi_line['chg']}</td>
            <td class="{kospi_line['cls_rate']}">{kospi_line['rate']}</td>
          </tr>
          <tr>
            <td>KOSDAQ</td>
            <td>{kosdaq_line['close']}</td>
            <td class="{kosdaq_line['cls_chg']}">{kosdaq_line['chg']}</td>
            <td class="{kosdaq_line['cls_rate']}">{kosdaq_line['rate']}</td>
          </tr>
        </tbody>
      </table>
    </div>

    <!-- 오른쪽: 외국인·기관 수급 동향 -->
    <div class="mr-table-box">
      <h3 class="mr-table-title">외국인·기관 수급 동향 (억 원)</h3>
      <table class="mr-daily-table mr-daily-table--flow">
        <thead>
          <tr>
            <th scope="col">구분</th>
            <th scope="col">KOSPI</th>
            <th scope="col">KOSDAQ</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <td>외국인</td>
            <td class="{k_foreign['cls']}">{k_foreign['text']}</td>
            <td class="{q_foreign['cls']}">{q_foreign['text']}</td>
          </tr>
          <tr>
            <td>기관</td>
            <td class="{k_inst['cls']}">{k_inst['text']}</td>
            <td class="{q_inst['cls']}">{q_inst['text']}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>

  <div class="mr-daily-summary">
    <h3 class="mr-summary-title">지수·업종 흐름 요약</h3>
    <div class="mr-daily-comment mr-callout">
      {comment_html}
    </div>
  </div>
</section>
""".strip()

    return html
