# report_builder.py
from __future__ import annotations

from typing import Dict, Any, List
import re

from utils import to_uk
from config import REPORT_DIR


# =========================================================
# 1) 3번 섹션 텍스트 저장 (계속 사용)
# =========================================================

def save_top_netbuy_text(date_str: str, section3_text: str) -> str:
    """
    3번 섹션 텍스트 별도 저장
    파일명: YYYY-MM-DD_3_top_netbuy.txt
    """
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    out_path = REPORT_DIR / f"{date_str}_3_top_netbuy.txt"
    out_path.write_text(section3_text, encoding="utf-8")
    print(f"✅ 3번 섹션 txt 저장 완료: {out_path}")
    return str(out_path)


# =========================================================
# 2) Gemini 코멘트 → <p>...</p> 변환 헬퍼
# =========================================================

def _comment_to_html(text: str) -> str:
    """
    Gemini가 뱉은 마크다운/텍스트를
    - 헤더(## ...) 제거
    - 문단 단위로 나눠 <p>...</p> 로 변환
    """
    if not text:
        return ""

    # 개행 정리
    t = text.replace("\r\n", "\n").strip()

    # 맨 앞에 붙어 있는 마크다운 헤더 제거 (예: "## 오늘 한국 증시 마감 요약")
    t = re.sub(r"^#+\s+.*$", "", t, flags=re.MULTILINE).strip()

    # 빈 줄 기준으로 문단 나누기
    blocks = [b.strip() for b in t.split("\n\n") if b.strip()]
    if not blocks:
        return ""

    # 줄바꿈(\n)은 <br>로 치환, 문단은 <p>로 감싸줌
    html_paras: List[str] = []
    for b in blocks:
        html_paras.append(f"<p>{b.replace('\n', '<br>')}</p>")

    return "\n".join(html_paras)


# =========================================================
# 3) 1번 섹션 HTML 빌더
#    (지수 + 수급 + 코멘트)
# =========================================================

def build_section1_html(snapshot: Dict[str, Any], comment_text: str) -> str:
    """
    스냅샷 + 코멘트를 받아서
    '1. 오늘 한국 증시 마감 요약' 섹션 HTML을 생성한다.

    섹션 구성:
      - 1-1. 주요 지수 마감 (KOSPI / KOSDAQ 2행 테이블)
      - 1-2. 외국인·기관 순매수 (억 원, 2x2 테이블: 행=외국인/기관, 열=KOSPI/KOSDAQ)
      - 1.1 지수·업종 흐름 요약 (Gemini 코멘트 -> <p>문단)
    """

    index_block = snapshot.get("index", {}) or {}
    flow_block = snapshot.get("flow", {}) or {}

    kospi = index_block.get("KOSPI") or {}
    kosdaq = index_block.get("KOSDAQ") or {}

    # -------------------------------
    # 3-1) 지수 숫자 포맷팅
    # -------------------------------
    def _fmt_index_line(idx: Dict[str, Any]) -> Dict[str, str]:
        if not idx:
            return {"close": "-", "change": "-", "cls": ""}

        try:
            close_val = float(idx.get("close", 0.0))
            ch = float(idx.get("change", 0.0))
            ch_rate = float(idx.get("change_rate", 0.0))
        except (TypeError, ValueError):
            return {"close": "-", "change": "-", "cls": ""}

        close = f"{close_val:,.2f}p"

        if ch > 0:
            sign = "+"
            cls = "mr-up"
        elif ch < 0:
            sign = "-"
            cls = "mr-down"
        else:
            sign = ""
            cls = ""

        ch_abs = abs(ch)
        ch_rate_abs = abs(ch_rate)

        if sign:
            change_str = f"{sign}{ch_abs:,.2f}p ({sign}{ch_rate_abs:.2f}%)"
        else:
            change_str = f"{ch_abs:,.2f}p ({ch_rate_abs:.2f}%)"

        return {
            "close": close,
            "change": change_str,
            "cls": cls,
        }

    k_line = _fmt_index_line(kospi)
    q_line = _fmt_index_line(kosdaq)

    # -------------------------------
    # 3-2) 수급 숫자 포맷팅 (억 원 단일 값, +/-, 색상 클래스)
    # -------------------------------
    def _fmt_net_cell(raw: Any) -> Dict[str, str]:
        """원 단위 net를 받아서 억 원 문자열/클래스 리턴"""
        try:
            net_raw = float(raw or 0.0)
        except (TypeError, ValueError):
            net_raw = 0.0

        uk = to_uk(net_raw)  # 원 → 억

        if uk > 0:
            text = f"+{uk:,.0f}"
            cls = "mr-up"
        elif uk < 0:
            text = f"{uk:,.0f}"  # 음수는 - 그대로
            cls = "mr-down"
        else:
            text = "0"
            cls = ""

        return {"text": text, "cls": cls}

    flow_k = flow_block.get("KOSPI") or {}
    flow_q = flow_block.get("KOSDAQ") or {}

    k_foreign = _fmt_net_cell(flow_k.get("foreign"))
    k_inst = _fmt_net_cell(flow_k.get("institution"))

    q_foreign = _fmt_net_cell(flow_q.get("foreign"))
    q_inst = _fmt_net_cell(flow_q.get("institution"))

    # -------------------------------
    # 3-3) 코멘트 HTML 변환
    # -------------------------------
    comment_html = _comment_to_html(comment_text)

    # -------------------------------
    # 3-4) 최종 HTML (섹션 1 마크업)
    # -------------------------------
    html = f"""
<div class="mr-daily-page">
  <div class="mr-daily-wrap">

    <!-- 1. 오늘 한국 증시 마감 요약 -->
    <h2 class="mr-h2">1. 오늘 한국 증시 마감 요약</h2>

    <!-- 상단 카드 2개 (지수 / 수급) -->
    <div class="mr-daily-grid">

      <!-- 1-1. 주요 지수 마감 -->
      <article class="mr-daily-card mr-daily-card-indices">
        <h3>1-1. 주요 지수 마감</h3>
        <table class="mr-daily-table mr-daily-table-indices">
          <thead>
            <tr>
              <th scope="col">구분</th>
              <th scope="col">지수</th>
              <th scope="col">등락 (pt, %)</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <th scope="row">KOSPI</th>
              <td>{k_line['close']}</td>
              <td>
                <span class="mr-index-change {k_line['cls']}">
                  {k_line['change']}
                </span>
              </td>
            </tr>
            <tr>
              <th scope="row">KOSDAQ</th>
              <td>{q_line['close']}</td>
              <td>
                <span class="mr-index-change {q_line['cls']}">
                  {q_line['change']}
                </span>
              </td>
            </tr>
          </tbody>
        </table>
      </article>

      <!-- 1-2. 외국인·기관 순매수 (억 원) -->
      <article class="mr-daily-card mr-daily-card-netbuy">
        <h3>1-2. 외국인·기관 순매수 (억 원)</h3>
        <table class="mr-daily-table mr-daily-table-netbuy">
          <thead>
            <tr>
              <th scope="col">구분</th>
              <th scope="col">KOSPI</th>
              <th scope="col">KOSDAQ</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <th scope="row">외국인</th>
              <td>
                <span class="{k_foreign['cls']}">
                  {k_foreign['text']}
                </span>
              </td>
              <td>
                <span class="{q_foreign['cls']}">
                  {q_foreign['text']}
                </span>
              </td>
            </tr>
            <tr>
              <th scope="row">기관</th>
              <td>
                <span class="{k_inst['cls']}">
                  {k_inst['text']}
                </span>
              </td>
              <td>
                <span class="{q_inst['cls']}">
                  {q_inst['text']}
                </span>
              </td>
            </tr>
          </tbody>
        </table>
        <p class="mr-daily-note-unit">
          ※ 수치는 억 원 기준입니다.
        </p>
      </article>

    </div><!-- /.mr-daily-grid -->

    <!-- 1.1 지수·업종 흐름 요약 -->
    <div class="mr-daily-comment">
      <h3>1.1 지수·업종 흐름 요약</h3>
      {comment_html}
    </div>

  </div><!-- /.mr-daily-wrap -->
</div><!-- /.mr-daily-page -->
""".strip()

    return html


def build_section3_html(top_data: Dict[str, Any], top_n: int = 10) -> str:
    """
    3. 데일리 외국인·기관 매매 상위 종목 섹션 HTML 생성

    기대하는 top_data 구조 예시:
    {
      "date": "2025-11-28",
      "KOSPI": {
        "foreign": {
          "buy":  [ { "name": "...", "amount": 123456789000.0 }, ... ],
          "sell": [ { "name": "...", "amount": -987654321000.0 }, ... ]
        },
        "institution": {
          "buy":  [...],
          "sell": [...]
        }
      },
      "KOSDAQ": {
        "foreign": { ... },
        "institution": { ... }
      }
    }
    amount는 원 단위, 표에는 억 원으로 표시.
    """

    def _safe(lst: List[Dict[str, Any]], idx: int) -> Dict[str, Any]:
        if idx < len(lst):
            return lst[idx]
        return {"name": "-", "amount": 0.0}

    def _fmt_uk(amount: float) -> str:
        """
        원 단위를 억 원으로 변환해서 '1,234' 형태로 출력
        (소수점 없이 정수 억 단위)
        """
        try:
            return f"{amount / 1e8:,.0f}"
        except Exception:
            return "0"

    def _build_one_table(
        title: str,
        bucket: Dict[str, Any],
    ) -> str:
        """
        title: "3-1. KOSPI 외국인 매매 종목" 같은 h3 제목
        bucket: {"buy": [...], "sell": [...]} 형태
        """
        buy_list = bucket.get("buy", []) or []
        sell_list = bucket.get("sell", []) or []

        rows: List[str] = []
        for i in range(top_n):
            b = _safe(buy_list, i)
            s = _safe(sell_list, i)

            b_name = b.get("name", "-")
            b_amt = _fmt_uk(float(b.get("amount", 0.0)))
            s_name = s.get("name", "-")
            s_amt = _fmt_uk(abs(float(s.get("amount", 0.0))))  # 순매도는 절댓값으로 표시

            rows.append(
                "      <tr>\n"
                f"        <td>{i + 1}</td>\n"
                f"        <td>{b_name}</td>\n"
                f"        <td>{b_amt}</td>\n"
                f"        <td>{s_name}</td>\n"
                f"        <td>{s_amt}</td>\n"
                "      </tr>"
            )

        rows_html = "\n".join(rows)

        table_html = f"""
  <h3>{title}</h3>
  <table class="mr-daily-topnetbuy-table">
    <colgroup>
      <col style="width:10%">
      <col style="width:25%">
      <col style="width:20%">
      <col style="width:25%">
      <col style="width:20%">
    </colgroup>
    <thead>
      <tr>
        <th rowspan="2">순위</th>
        <th colspan="2">순매수</th>
        <th colspan="2">순매도</th>
      </tr>
      <tr>
        <th>종목</th>
        <th>거래대금(억 원)</th>
        <th>종목</th>
        <th>거래대금(억 원)</th>
      </tr>
    </thead>
    <tbody>
{rows_html}
    </tbody>
  </table>
""".rstrip()

        return table_html

    # 방어적으로 get 사용
    kospi = top_data.get("KOSPI", {}) or {}
    kosdaq = top_data.get("KOSDAQ", {}) or {}

    k_f = kospi.get("foreign", {}) or {}
    k_i = kospi.get("institution", {}) or {}
    q_f = kosdaq.get("foreign", {}) or {}
    q_i = kosdaq.get("institution", {}) or {}

    # 4개 테이블 생성
    tbl_kospi_foreign = _build_one_table("3-1. KOSPI 외국인 매매 종목", k_f)
    tbl_kospi_inst    = _build_one_table("3-2. KOSPI 기관 매매 종목",   k_i)
    tbl_kosdaq_foreign= _build_one_table("3-3. KOSDAQ 외국인 매매 종목", q_f)
    tbl_kosdaq_inst   = _build_one_table("3-4. KOSDAQ 기관 매매 종목",   q_i)

    # 섹션 전체 래핑
    section_html = f"""
<section class="mr-daily-wrap section3 mr-daily-topnetbuy">
  <h2 class="mr-h2">3. 데일리 외국인·기관 매매 상위 종목</h2>
  <p>단위: 억 원 (pykrx 일별 통계 기준, 현물 / 순매수·순매도 거래대금)</p>

{tbl_kospi_foreign}

{tbl_kospi_inst}

{tbl_kosdaq_foreign}

{tbl_kosdaq_inst}
</section>
""".strip()

    return section_html
