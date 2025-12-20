# summary_gen.py
from __future__ import annotations

import json
import os
import re
from typing import Dict, Any, List
from pathlib import Path

import google.generativeai as genai
import feedparser

from secret_config import GEMINI_API_KEY
from utils import fmt_num, to_uk
from sector_filter import apply_sector_filter_to_snapshot
from config import REPORT_DIR  # Path


# ============================================================
# [USER CONFIG]  ✅ 여기만 조절
# ============================================================

# S03 카드 JSON도 같이 저장할지
ENABLE_S03_ISSUES_JSON = True

# S03 카드 JSON 파일명
S03_ISSUES_JSON_NAME = "{date}_2_issues_s03.json"

# S03 카드 최대 개수 (issues가 4개면 상위 3개만)
S03_MAX_CARDS = 3

# S03 카드 글자수 제한 (렌더에서 잘 안 깨지게)
S03_TITLE_MAX_CHARS = 18
S03_DETAIL_MAX_CHARS = 44

# ============================================================
# Gemini 설정
# ============================================================
if not GEMINI_API_KEY:
    raise RuntimeError("secret_config.GEMINI_API_KEY에 실제 API 키를 입력해 주세요.")
genai.configure(api_key=GEMINI_API_KEY)


def call_gemini(
    prompt: str,
    model_name: str = "gemini-2.5-flash",
    temperature: float = 0.3,
) -> str:
    """
    공통 Gemini 호출 래퍼.
    """
    model = genai.GenerativeModel(model_name)
    resp = model.generate_content(
        prompt,
        generation_config={"temperature": temperature},
    )
    return (resp.text or "").strip()


# ============================================
# 저장/파싱 유틸
# ============================================
def _atomic_write_text(path: Path, text: str) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(str(tmp), str(path))


def _extract_json_object_text(raw: str) -> str:
    """
    Gemini가 실수로 ```json ...``` 또는 앞뒤 잡문을 붙여도
    JSON 객체만 안전하게 추출.
    """
    t = (raw or "").strip()

    # 코드펜스 제거
    if "```" in t:
        lines: List[str] = []
        in_fence = False
        for line in t.splitlines():
            if line.strip().startswith("```"):
                in_fence = not in_fence
                continue
            if in_fence:
                lines.append(line)
        if lines:
            t = "\n".join(lines).strip()

    l = t.find("{")
    r = t.rfind("}")
    if l == -1 or r == -1 or r <= l:
        raise ValueError("JSON 객체를 찾을 수 없습니다(첫 '{'~마지막 '}' 추출 실패).")
    return t[l : r + 1].strip()


def _clip_text(s: str, max_chars: int) -> str:
    t = (s or "").strip()
    if len(t) <= max_chars:
        return t
    if max_chars <= 1:
        return "…"
    return t[: max_chars - 1].rstrip() + "…"


def _normalize_spaces(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").strip())


def _validate_issues_bundle_schema(payload: dict) -> None:
    """
    Gemini가 반환해야 하는 스키마(최소) 검증
    """
    if not isinstance(payload, dict):
        raise ValueError("payload is not a dict")

    if "issues_long" not in payload:
        raise ValueError("missing key: issues_long")
    if not isinstance(payload["issues_long"], str):
        raise ValueError("issues_long must be str")

    if "s03_cards" not in payload:
        raise ValueError("missing key: s03_cards")
    if not isinstance(payload["s03_cards"], list):
        raise ValueError("s03_cards must be list")

    for i, c in enumerate(payload["s03_cards"]):
        if not isinstance(c, dict):
            raise ValueError(f"s03_cards[{i}] is not an object")
        if "title" not in c or "detail" not in c:
            raise ValueError(f"s03_cards[{i}] missing title/detail")
        if not isinstance(c["title"], str) or not isinstance(c["detail"], str):
            raise ValueError(f"s03_cards[{i}] title/detail must be str")


def _postprocess_s03_cards(cards: List[Dict[str, str]]) -> List[Dict[str, str]]:
    out: List[Dict[str, str]] = []
    for c in cards[:S03_MAX_CARDS]:
        title = _clip_text(_normalize_spaces(c.get("title", "")), S03_TITLE_MAX_CHARS)
        detail = _clip_text(_normalize_spaces(c.get("detail", "")), S03_DETAIL_MAX_CHARS)
        if title and detail:
            out.append({"title": title, "detail": detail})
    return out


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
1. 분량: 3~5문장, 단락 1~2개
2. 숫자 나열 금지(필요하면 "1%대" 같은 개략만)
3. 과도한 예측/권유 금지, 평서형 한국어
4. 제목 없이 본문만 출력
"""

    text = call_gemini(prompt, model_name=model_name, temperature=0.3)

    if date_str:
        out_path = REPORT_DIR / f"{date_str}_1_comment.txt"
        out_path.write_text(text, encoding="utf-8")
        print(f"✅ 1번 섹션 코멘트 txt 저장 완료: {out_path}")

    return text


# ============================================
# 2. 데일리 증시 이슈  ✅ 긴버전 + S03 짧은버전 동시 생성
# ============================================
def summarize_daily_issues_gemini(
    snapshot: Dict[str, Any],
    news_items: List[Dict[str, str]],
    date_str: str | None = None,
    model_name: str = "gemini-2.5-flash",
) -> str:
    """
    - 2_issues.txt(긴 버전) 생성/저장
    - (옵션) 2_issues_s03.json(짧은 카드 버전)도 같은 호출에서 함께 생성/저장
      => 후처리로 줄이지 않음(의미 희석 방지)
    """

    # 0) 뉴스 없음: 긴버전 기본문구 + S03 카드는 비움
    if not news_items:
        issues_long = (
            "2. 데일리 증시 이슈\n\n"
            "- 오늘은 뚜렷하게 지수를 크게 흔든 개별 뉴스 이벤트보다는, "
            "기존 이슈 소화와 수급/업종 재조정 흐름이 중심이었던 하루였습니다."
        )

        if date_str:
            out_txt = REPORT_DIR / f"{date_str}_2_issues.txt"
            out_txt.write_text(issues_long, encoding="utf-8")
            print(f"✅ 2번 섹션 이슈 txt 저장 완료(뉴스 없음 기본문구): {out_txt}")

            if ENABLE_S03_ISSUES_JSON:
                out_json = REPORT_DIR / S03_ISSUES_JSON_NAME.format(date=date_str)
                payload = {"date": date_str, "cards": []}
                _atomic_write_text(out_json, json.dumps(payload, ensure_ascii=False, indent=2))
                print(f"✅ S03 이슈 카드 JSON 저장 완료(뉴스 없음): {out_json}")

        return issues_long

    fact_block = _format_snapshot_for_prompt(snapshot)

    # 뉴스 블록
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

    # ✅ 핵심: "긴버전 + 짧은카드"를 JSON으로 동시 출력
    prompt = f"""
너는 한국 증시 리포트 작성자다.
아래 마감 데이터 요약 + 뉴스 헤드라인 목록을 참고해,
(1) 블로그용 긴 버전 이슈 텍스트와
(2) 유튜브 S03 화면용 '짧은 카드 데이터'를
동시에 생성해라.

출력은 반드시 'JSON 하나'만 반환한다.
추가 설명/마크다운/코드블록 절대 금지.

[마감 데이터 요약]
{fact_block}

[뉴스 헤드라인 목록]
{news_block}

[역할 분리 - 매우 중요]
- 2번 섹션은 "시장 배경 이슈"만 정리한다.
- 지수/수급/업종 수치를 재나열하거나 1번 섹션을 반복하지 말 것.
- "강세 업종/약세 업종", "예탁금/신용" 같은 뒤에 나올 내용은 넣지 말 것.

[출력 JSON 스키마 (키 이름 변경 금지)]
{{
  "issues_long": "2. 데일리 증시 이슈\\n\\n- ...",
  "s03_cards": [
    {{"title":"...", "detail":"..."}},
    {{"title":"...", "detail":"..."}}
  ]
}}

[issues_long 작성 규칙]
- 반드시 제목은 첫 줄에: "2. 데일리 증시 이슈"
- 그 아래 bullet 2~4개.
- 각 bullet은 서로 다른 주제.
- 숫자/수치/퍼센트 최대한 배제. 필요하면 "대규모", "급락" 같은 개략 표현.

[s03_cards 작성 규칙]
- issues_long의 bullet과 같은 이슈를 기반으로, 상위 {S03_MAX_CARDS}개만 카드로 만든다.
- 카드 개수는 이슈가 1개면 1개, 2개면 2개… 강제 채우지 말 것.
- title: 이슈 핵심 키워드/짧은 제목 (짧게)
- detail: 한 문장 요약(짧게). 지수/업종/예탁금/신용 중복 내용 금지.
- 너무 일반론(“이슈 없음”)이면 cards는 빈 배열로.

[최종 점검]
- 출력은 JSON만.
- 따옴표/쉼표 포함해 파싱 가능한 올바른 JSON.
""".strip()

    raw = call_gemini(prompt, model_name=model_name, temperature=0.4)

    # JSON 강제 파싱
    try:
        json_text = _extract_json_object_text(raw)
        payload = json.loads(json_text)
        _validate_issues_bundle_schema(payload)
    except Exception as e:
        preview = raw[:300].replace("\n", "\\n").replace("\r", "\\r")
        raise RuntimeError(f"[FATAL] issues bundle JSON 파싱 실패: {e} / preview={preview}")

    issues_long = (payload.get("issues_long") or "").strip()
    s03_cards = _postprocess_s03_cards(payload.get("s03_cards") or [])

    # 저장
    if date_str:
        out_txt = REPORT_DIR / f"{date_str}_2_issues.txt"
        out_txt.write_text(issues_long, encoding="utf-8")
        print(f"✅ 2번 섹션 이슈 txt 저장 완료: {out_txt}")

        if ENABLE_S03_ISSUES_JSON:
            out_json = REPORT_DIR / S03_ISSUES_JSON_NAME.format(date=date_str)
            out_payload = {"date": date_str, "cards": s03_cards}
            _atomic_write_text(out_json, json.dumps(out_payload, ensure_ascii=False, indent=2))
            print(f"✅ S03 이슈 카드 JSON 저장 완료: {out_json}")

    return issues_long
