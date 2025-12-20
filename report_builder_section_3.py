# report_builder_section_3.py
from __future__ import annotations

from typing import Dict, Any, List
from ad_blocks import build_ad_block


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
    워드프레스 호환성을 위해 <style> 대신 인라인 style 사용
    """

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
        "font-size: clamp(13px, 2.6vw, 16px); "
        "margin-bottom: 20px;"
    )

    style_th = (
        "background: #f6f8fa; "
        "font-weight: 700; "
        "padding: 8px 6px; "
        "border-bottom: 1px solid #d0d7de; "
        "word-break: keep-all;"
    )

    style_td_base = (
        "padding: 8px 6px; "
        "border-bottom: 1px solid #eef1f4; "
        "word-break: break-all;"
    )

    style_td_last = (
        "padding: 8px 6px; "
        "border-bottom: none; "
        "word-break: break-all;"
    )

    style_border_right = "border-right: 1px solid #d0d7de;"

    rows: List[str] = []

    for rank in range(1, 11):
        buy = buy_list[rank - 1] if rank - 1 < len(buy_list) else {}
        sell = sell_list[rank - 1] if rank - 1 < len(sell_list) else {}

        b_name = buy.get("name") or "-"
        b_amt = _fmt_uk(buy.get("amount") or 0.0)
        s_name = sell.get("name") or "-"
        s_amt = _fmt_uk(sell.get("amount") or 0.0)

        is_last = (rank == 10)
        td_style = style_td_last if is_last else style_td_base

        rows.append("<tr>")
        rows.append(f'<td style="{td_style} {style_border_right}">{rank}</td>')
        rows.append(f'<td style="{td_style}">{b_name}</td>')
        rows.append(f'<td style="{td_style} {style_border_right}">{b_amt}</td>')
        rows.append(f'<td style="{td_style}">{s_name}</td>')
        rows.append(f'<td style="{td_style}">{s_amt}</td>')
        rows.append("</tr>")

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
        <th colspan="2" style="{style_th} {style_border_right}">순매수(억원)</th>
        <th colspan="2" style="{style_th}">순매도(억원)</th>
      </tr>
      <tr>
        <th style="{style_th}">종목</th>
        <th style="{style_th} {style_border_right}">거래대금</th>
        <th style="{style_th}">종목</th>
        <th style="{style_th}">거래대금</th>
      </tr>
    </thead>
    <tbody>
      {''.join(rows)}
    </tbody>
  </table>
""".rstrip()
    return table_html


def _extract_pair(
    top_data: Dict[str, Any],
    market: str,
    investor: str,
    top_n: int = 10,
) -> tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    top_netbuy JSON에서 (매수 top N, 매도 top N) 리스트 추출.
    여러 구조 패턴을 지원.
    """

    node: Any = None

    # 1) top_data["KOSPI"]["foreign"]
    m = top_data.get(market)
    if isinstance(m, dict):
        cand = m.get(investor)
        if isinstance(cand, dict):
            node = cand

    # 2) top_data["foreign"]["KOSPI"]
    if node is None:
        inv = top_data.get(investor)
        if isinstance(inv, dict):
            cand = inv.get(market)
            if isinstance(cand, dict):
                node = cand

    # 3) top_data["KOSPI_foreign"]
    if node is None:
        cand = top_data.get(f"{market}_{investor}")
        if isinstance(cand, dict):
            node = cand

    if not isinstance(node, dict):
        return [], []

    buy = node.get("buy") or node.get("top_buy") or []
    sell = node.get("sell") or node.get("top_sell") or []

    if not isinstance(buy, list):
        buy = []
    if not isinstance(sell, list):
        sell = []

    return buy[:top_n], sell[:top_n]


def build_section3_html(top_data: Dict[str, Any]) -> str:
    """
    3. 데일리 외국인·기관 매매 상위 종목 섹션 HTML
    - JSON 기반 테이블 4개(KOSPI/KOSDAQ · 외국인/기관)
    - 두 번째 테이블 뒤에 In-article 광고 1개 삽입
    """
    if not top_data:
        fallback = "<p>※ top_netbuy 데이터가 없어 표를 생성하지 못했습니다.</p>"
        return f"""
<section class="mr-daily-wrap section3">
  <h2 class="mr-h2">3. 데일리 외국인·기관 매매 상위 종목</h2>
  {fallback}
</section>
""".strip()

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

    ad_block_html = build_ad_block()

    section3_html = f"""
<section class="mr-daily-wrap section3">
  <h2 class="mr-h2">3. 데일리 외국인·기관 매매 상위 종목</h2>

  {block1}
  {block2}
  {ad_block_html}
  {block3}
  {block4}
  <p style="color: #666; font-size: 14px; margin-bottom: 20px;">
    단위: 억 원 (pykrx 일별 통계 기준, 현물 / 순매수·순매도 거래대금)
  </p>
</section>
""".strip()

    return section3_html
