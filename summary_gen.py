# summary_gen.py
from __future__ import annotations

from typing import Dict, Any, List

import google.generativeai as genai
import feedparser

from secret_config import GEMINI_API_KEY
from utils import fmt_num, to_uk
from sector_filter import apply_sector_filter_to_snapshot
from config import REPORT_DIR  # ← 추가


# Gemini 설정
if not GEMINI_API_KEY:
    raise RuntimeError("secret_config.GEMINI_API_KEY에 실제 API 키를 입력해 주세요.")
genai.configure(api_key=GEMINI_API_KEY)


# ============================================
# RSS 뉴스
# ============================================

def fetch_market_news_rss(max_items: int = 20) -> List[Dict[str, str]]:
    url = (
        "https://news.google.com/rss/search"
        "?q=코스피+OR+코스닥+OR+한국증시+when:1d"
        "&hl=ko&gl=KR&ceid=KR:ko"
    )

    feed = feedparser.parse(url)
    items: List[Dict[str, str]] = []

    for e in feed.entries[:max_items]:
        title = e.title
        summary = getattr(e, "summary", "")
        link = e.link

        items.append(
            {
                "title": title.strip(),
                "summary": summary.strip(),
                "link": link.strip(),
            }
        )

    return items


# ============================================
# 프롬프트용 포맷터
# ============================================

def _format_snapshot_for_prompt(snapshot: Dict[str, Any]) -> str:
    lines: List[str] = []

    idx = snapshot.get("index", {})
    kospi = idx.get("KOSPI")
    kosdaq = idx.get("KOSDAQ")

    lines.append("[지수 요약]")
    if kospi:
        lines.append(
            f"- KOSPI: 종가 {fmt_num(kospi['close'], 2)}p, "
            f"전일 대비 {fmt_num(kospi['change'], 2)}p "
            f"({fmt_num(kospi['change_rate'], 2)}%)"
        )
    if kosdaq:
        lines.append(
            f"- KOSDAQ: 종가 {fmt_num(kosdaq['close'], 2)}p, "
            f"전일 대비 {fmt_num(kosdaq['change'], 2)}p "
            f"({fmt_num(kosdaq['change_rate'], 2)}%)"
        )
    lines.append("")

    flow = snapshot.get("flow", {})
    f_kospi = flow.get("KOSPI")
    f_kosdaq = flow.get("KOSDAQ")

    lines.append("[수급 요약] (단위: 억 원)")
    if f_kospi:
        lines.append(
            f"- KOSPI: 개인 {fmt_num(to_uk(f_kospi['individual']), 2)}, "
            f"기관 {fmt_num(to_uk(f_kospi['institution']), 2)}, "
            f"외국인 {fmt_num(to_uk(f_kospi['foreign']), 2)}"
        )
    if f_kosdaq:
        lines.append(
            f"- KOSDAQ: 개인 {fmt_num(to_uk(f_kosdaq['individual']), 2)}, "
            f"기관 {fmt_num(to_uk(f_kosdaq['institution']), 2)}, "
            f"외국인 {fmt_num(to_uk(f_kosdaq['foreign']), 2)}"
        )
    lines.append("")

    sector = snapshot.get("sector", {})
    top_up = sector.get("top_up") or []
    top_down = sector.get("top_down") or []

    lines.append("[업종 등락 상위]")
    if top_up:
        for it in top_up:
            lines.append(
                f"- 상승: {it['market']} {it['name']} "
                f"({fmt_num(it['change_rate'], 2)}%)"
            )
    else:
        lines.append("- (데이터 없음)")
    lines.append("")

    lines.append("[업종 등락 하위]")
    if top_down:
        for it in top_down:
            lines.append(
                f"- 하락: {it['market']} {it['name']} "
                f"({fmt_num(it['change_rate'], 2)}%)"
            )
    else:
        lines.append("- (데이터 없음)")

    return "\n".join(lines)


# ============================================
# 1. 데일리 마켓 요약
# ============================================
def summarize_daily_market_gemini(
    snapshot: Dict[str, Any],
    date_str: str | None = None,
    model_name: str = "gemini-2.5-flash",
) -> str:
    """
    1. 데일리 마켓 요약 (Gemini)
    - snapshot 기반으로 "오늘 한국 증시 마감 요약" 텍스트를 생성
    - date_str가 주어지면 REPORT_DIR 아래에
      YYYY-MM-DD_1_comment.txt 파일로도 저장
    """
    snapshot = apply_sector_filter_to_snapshot(snapshot, top_n=3)
    fact_block = _format_snapshot_for_prompt(snapshot)

    prompt = f"""
다음은 한국 주식시장의 일일 마감 데이터입니다. 이 데이터를 기반으로,
블로그 섹션 "1. 오늘 한국 증시 마감 요약" 안에 들어갈
짧은 코멘트(1.1 지수·업종 흐름 요약)를 작성해 주세요.

이 코멘트는 이미 앞에 나오는 지수/수급/업종 테이블을 보완하는
간단한 해설 역할만 합니다. 숫자 설명은 테이블에서 끝나고,
여기서는 "오늘 장의 톤과 흐름"만 짧게 정리한다고 생각해 주세요.

[데이터 요약]
{fact_block}

[작성 규칙]
1. 분량:
   - 문장 기준 3~5문장
   - 단락은 1~2개까지만 (너무 길게 늘이지 말 것)
2. 역할:
   - KOSPI / KOSDAQ의 방향성과 온도차를 한두 문장으로 요약
   - 투자자 수급에서 누가 매수/매도를 주도했는지 방향만 언급
   - 상승/하락이 두드러진 업종 특징을 한두 문장으로 정리
3. 이미 지수·수급·업종별 자세한 수치는 앞쪽 테이블에 있습니다.
   - 3,926.59p, 2조 원, 3.71% 같은 구체적인 숫자는 가급적 쓰지 말고,
     "1%대 하락", "2조 원 안팎의 대규모 매도", "3% 이상 급등"처럼
     대략적인 표현으로만 필요할 때 최소한으로 사용해 주세요.
4. 과도한 예측/권유 표현은 사용하지 말고,
   오늘 장의 특징을 담담하게 설명하는 평서형 한국어로 작성합니다.
5. 제목(예: "1. 오늘 한국 증시 마감 요약"이나 "1.1 지수·업종 흐름 요약")은
   따로 쓰지 말고, 순수 본문 문장만 작성해 주세요.
"""

    model = genai.GenerativeModel(model_name)
    response = model.generate_content(
        prompt,
        generation_config={"temperature": 0.3},
    )
    text = (response.text or "").strip()

    # 🔹 옵션: date_str가 넘겨졌으면 txt 파일로도 저장
    if date_str:
        out_path = REPORT_DIR / f"{date_str}_1_comment.txt"
        out_path.write_text(text, encoding="utf-8")
        print(f"✅ 1번 섹션 코멘트 txt 저장 완료: {out_path}")

    return text


# ============================================
# 2. 데일리 증시 이슈
# ============================================
def summarize_daily_issues_gemini(
    snapshot: Dict[str, Any],
    news_items: List[Dict[str, str]],
    date_str: str | None = None,
    model_name: str = "gemini-2.5-flash",
) -> str:
    """
    2. 데일리 증시 이슈 요약 (Gemini)
    - snapshot + 뉴스 목록 기반으로 "2. 데일리 증시 이슈" 텍스트 생성
    - date_str가 주어지면 REPORT_DIR 아래에
      YYYY-MM-DD_2_issues.txt 파일로도 저장
    """

    # 0) 뉴스가 아예 없는 경우: 기본 문구 사용
    if not news_items:
        result_text = (
            "2. 데일리 증시 이슈\n\n"
            "- 오늘은 뚜렷하게 지수를 크게 흔든 개별 뉴스 이벤트보다는, "
            "기존 이슈 소화와 수급/업종 재조정 흐름이 중심이었던 하루였습니다."
        )

        if date_str:
            out_path = REPORT_DIR / f"{date_str}_2_issues.txt"
            out_path.write_text(result_text, encoding="utf-8")
            print(f"✅ 2번 섹션 이슈 txt 저장 완료(뉴스 없음 기본문구): {out_path}")

        return result_text

    fact_block = _format_snapshot_for_prompt(snapshot)

    lines: List[str] = []
    for i, n in enumerate(news_items, start=1):
        title = n.get("title", "")
        summary = n.get("summary", "")
        link = n.get("link", "")

        if len(summary) > 200:
            summary = summary[:200] + "..."

        lines.append(
            f"{i}. {title}\n"
            f"   - {summary}\n"
            f"   - 링크: {link}"
        )

    news_block = "\n".join(lines)

    prompt = f"""
다음은 한국 주식시장 마감 데이터와, 관련 뉴스 헤드라인 목록입니다.
이 정보를 바탕으로 블로그 리포트의 "2. 데일리 증시 이슈" 섹션을 작성해 주세요.

[마감 데이터 요약]
{fact_block}

[뉴스 헤드라인 목록]
{news_block}

[섹션 역할 분리 - 매우 중요]
- 1번 섹션("오늘 한국 증시 마감 요약")에서는 이미
  KOSPI/KOSDAQ 지수 수준, 등락률, 투자자별 수급, 업종 등락 상위/하위가
  자세히 설명되어 있습니다.
- 2번 섹션은 "오늘 시장을 움직인 배경 이슈"만 정리하는 공간입니다.
- 따라서 이 섹션에서는 지수·수급·업종 숫자를 다시 길게 나열하거나
  1번 섹션의 내용을 다시 요약하는 문장을 쓰지 마세요.
- 지수/수급 언급이 필요할 때는
  "코스닥은 정부 대책 기대감으로 강세를 보였다"처럼
  한두 문장으로만 간단히 언급하고, 숫자는 가능한 한 쓰지 않습니다.

[작성 규칙]
1. 전체 제목은 반드시 아래와 같이 시작하세요.
   "2. 데일리 증시 이슈"
2. 그 아래에 2~4개의 핵심 이슈를 bullet 형식으로 정리합니다.
   - 각 bullet은 서로 다른 '주제'여야 하며,
     같은 내용(예: 코스닥 강세, 외국인 2조 매도 등)을
     여러 bullet에서 반복해서 설명하지 마세요.
3. 각 이슈마다:
   - 어떤 사건/뉴스인지 한 줄로 요약
   - 오늘 지수/수급/업종과의 연결을 1~2문장으로 설명하되,
     이미 1번 섹션에서 나온 숫자·수치 설명을 그대로 반복하지 않습니다.
4. 지수·수급에 대한 구체적인 수치(예: 3,926.59p, 2조 원, 3.7% 등)는
   특별히 필요한 경우가 아니면 쓰지 말고,
   "대규모 순매도", "3%대 급등"처럼 개략적인 표현으로만 씁니다.
5. 과도한 예측/권유 표현은 피하고, 팩트 기반 해석 중심.
6. 블로그에 그대로 붙여넣을 수 있는 평서형 한국어 문장.
"""

    model = genai.GenerativeModel(model_name)
    response = model.generate_content(
        prompt,
        generation_config={"temperature": 0.4},
    )
    result_text = (response.text or "").strip()

    if date_str:
        out_path = REPORT_DIR / f"{date_str}_2_issues.txt"
        out_path.write_text(result_text, encoding="utf-8")
        print(f"✅ 2번 섹션 이슈 txt 저장 완료: {out_path}")

    return result_text
