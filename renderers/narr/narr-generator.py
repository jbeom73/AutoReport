from __future__ import annotations

import json
import os
import re
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import google.generativeai as genai

from secret_config import GEMINI_API_KEY
from config import REPORT_DIR  # 기존 프로젝트 (daily_reports)


# ============================================================
# [USER CONFIG] ✅ 여기만 수정
# ============================================================

FORCE_DATE: Optional[str] = "2025-12-18"  # 자동이면 None 또는 ""

# 입력 파일들 (REPORT_DIR 기준)
IN_COMMENT = "{date}_1_comment.txt"
IN_ISSUES  = "{date}_2_issues.txt"
IN_SECTOR  = "{date}_4_sector_summary.txt"
IN_MONEY   = "{date}_5_deposit_credit.txt"
IN_TOPJSON = "{date}_3_top_netbuy.json"

# 출력(txt만)
OUT_DIR = Path(r"D:\python\AutoReport\YouTube")
NARR_DIR = OUT_DIR / "narr"

# Gemini
MODEL_NAME = "gemini-2.5-flash"
TEMPERATURE = 0.35
MAX_RETRY = 3

# 75초 목표(soft)
TOTAL_MIN = 75.0
TOTAL_MAX = 92.0


SCENE_BANDS = {
    "S01_intro":        (2.0, 4.0, 3.0),
    "S02_close":        (10.0, 16.0, 13.0),

    # ✅ CHANGE: S03 이슈 씬 (권장 20초, 허용 17~23초)
    "S03_issues":       (17.0, 23.0, 20.0),

    "S04_sector_kospi": (7.0, 11.0, 9.0),
    "S04_sector_kosdaq":(7.0, 11.0, 9.0),
    "S05_top_kospi":    (8.0, 12.0, 10.0),
    "S05_top_kosdaq":   (8.0, 12.0, 10.0),
    "S06_money":        (5.0, 9.0, 7.0),
}

EXPECTED_ORDER = [
    "S01_intro",
    "S02_close",
    "S03_issues",
    "S04_sector_kospi",
    "S04_sector_kosdaq",
    "S05_top_kospi",
    "S05_top_kosdaq",
    "S06_money",
]

# ============================================================


def log(msg: str) -> None:
    now = datetime.now().strftime("%H:%M:%S")
    print(f"[{now}] {msg}", flush=True)


def _read_text(p: Path) -> str:
    return p.read_text(encoding="utf-8", errors="ignore").strip()


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(str(tmp), str(path))


def _iso_to_dot(date_str: str) -> str:
    try:
        dt = datetime.strptime(date_str, "%Y-%m-%d")
        return dt.strftime("%Y.%m.%d")
    except Exception:
        return date_str.replace("-", ".")


def pick_latest_complete_date(base_dir: Path) -> str:
    dates: List[str] = []
    for p in base_dir.glob("*_1_comment.txt"):
        m = re.match(r"^(\d{4}-\d{2}-\d{2})_1_comment\.txt$", p.name)
        if not m:
            continue
        d = m.group(1)
        issues_ok = (base_dir / f"{d}_2_issues.txt").exists() or len(list(base_dir.glob(f"{d}_2_issues-*.txt"))) > 0
        ok = all([
            (base_dir / f"{d}_1_comment.txt").exists(),
            issues_ok,
            (base_dir / f"{d}_3_top_netbuy.json").exists(),
            (base_dir / f"{d}_4_sector_summary.txt").exists(),
            (base_dir / f"{d}_5_deposit_credit.txt").exists(),
        ])
        if ok:
            dates.append(d)
    return max(dates) if dates else datetime.now().strftime("%Y-%m-%d")


def load_inputs(date_str: str, base_dir: Path) -> Dict[str, Any]:
    p_comment = base_dir / IN_COMMENT.format(date=date_str)
    p_issues  = base_dir / IN_ISSUES.format(date=date_str)
    p_sector  = base_dir / IN_SECTOR.format(date=date_str)
    p_money   = base_dir / IN_MONEY.format(date=date_str)
    p_topjson = base_dir / IN_TOPJSON.format(date=date_str)

    issues_path = p_issues
    if not issues_path.exists():
        alts = sorted(base_dir.glob(f"{date_str}_2_issues-*.txt"))
        if alts:
            issues_path = alts[0]

    log("입력 파일 체크:")
    log(f" - comment: {'OK' if p_comment.exists() else 'MISSING'} -> {p_comment.name}")
    log(f" - issues : {'OK' if issues_path.exists() else 'MISSING'} -> {issues_path.name}")
    log(f" - sector : {'OK' if p_sector.exists() else 'MISSING'} -> {p_sector.name}")
    log(f" - money  : {'OK' if p_money.exists() else 'MISSING'} -> {p_money.name}")
    log(f" - topjson: {'OK' if p_topjson.exists() else 'MISSING'} -> {p_topjson.name}")

    payload: Dict[str, Any] = {"date": date_str}
    payload["comment_txt"] = _read_text(p_comment) if p_comment.exists() else ""
    payload["issues_txt"]  = _read_text(issues_path) if issues_path.exists() else ""
    payload["sector_txt"]  = _read_text(p_sector) if p_sector.exists() else ""
    payload["money_txt"]   = _read_text(p_money) if p_money.exists() else ""

    if p_topjson.exists():
        try:
            payload["top_netbuy_json"] = json.loads(_read_text(p_topjson))
        except Exception as e:
            log(f"[WARN] top_netbuy_json 파싱 실패: {e}")
            payload["top_netbuy_json"] = {}
    else:
        payload["top_netbuy_json"] = {}

    return payload


# ---------------- Gemini ----------------
if not GEMINI_API_KEY:
    raise RuntimeError("secret_config.GEMINI_API_KEY에 실제 API 키를 입력해 주세요.")
genai.configure(api_key=GEMINI_API_KEY)

_TICKER_RE = re.compile(r"\b\d{6}\b")
_TICKER_PAREN_RE = re.compile(r"\(\s*\d{6}\s*\)")


def extract_json_object(raw: str) -> str:
    t = (raw or "").strip()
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
        raise ValueError("JSON 객체를 찾지 못했습니다.")
    return t[l:r + 1].strip()


def build_prompt(payload: Dict[str, Any]) -> str:
    date_iso = payload.get("date", "")
    date_dot = _iso_to_dot(date_iso)
    top_json_str = json.dumps(payload.get("top_netbuy_json", {}), ensure_ascii=False)

    band_lines = []
    for sid in EXPECTED_ORDER:
        mn, mx, tg = SCENE_BANDS[sid]
        band_lines.append(f"- {sid}: {tg:.0f}s (허용 {mn:.0f}~{mx:.0f}s)")
    bands_block = "\n".join(band_lines)

    prompt = f"""
너는 유튜브 쇼츠 “한국증시 마감 요약”의 '씬별 대사/자막'을 만드는 역할이다.
입력은 텍스트 4개와 종목 JSON 1개다.
출력은 반드시 JSON 하나로만 반환해라. (추가 텍스트/설명/마크다운/코드블록 금지)

[목표 길이]
- 총 길이 허용: {TOTAL_MIN:.0f}~{TOTAL_MAX:.0f}초
- 씬별 권장/허용은 아래를 반드시 준수:
{bands_block}

[입력]
- date: {date_iso}
- comment_txt: {payload.get("comment_txt","")}
- issues_txt: {payload.get("issues_txt","")}
- sector_txt: {payload.get("sector_txt","")}
- money_txt: {payload.get("money_txt","")}
- top_netbuy_json: {top_json_str}

[출력 JSON 스키마] (키 이름/배열 구조/순서 변경 금지)
{{
  "date": "YYYY-MM-DD",
  "scenes": [
    {{"id":"S01_intro",         "sec":3.0, "narration":"...","onscreen":"..."}},
    {{"id":"S02_close",         "sec":13.0,"narration":"...","onscreen":"..."}},
    {{"id":"S03_issues",        "sec":20.0,"narration":"...","onscreen":"..."}},
    {{"id":"S04_sector_kospi",  "sec":9.0, "narration":"...","onscreen":"..."}},
    {{"id":"S04_sector_kosdaq", "sec":9.0, "narration":"...","onscreen":"..."}},
    {{"id":"S05_top_kospi",     "sec":10.0,"narration":"...","onscreen":"..."}},
    {{"id":"S05_top_kosdaq",    "sec":10.0,"narration":"...","onscreen":"..."}},
    {{"id":"S06_money",         "sec":7.0, "narration":"...","onscreen":"..."}}
  ],
  "disclaimer": "데이터 요약이며 투자 판단 책임은 본인에게 있습니다."
}}

[공통 규칙]
- 문체: 한국어 뉴스 브리핑 톤. 과장/감정/투자 권유/추천 금지.
- narration: sec에 맞는 분량으로 1~3문장. 중복/반복 금지. 자연스럽게.
- onscreen: 2줄 이내(줄바꿈은 '\\n'), 각 줄 18자 내외.
- 티커(6자리 숫자)는 onscreen에만 쓴다.
- narration에는 절대 6자리 숫자(티커)를 넣지 말고 종목명만 말한다.
- onscreen에서 종목 표기는 반드시 “종목명(000000)” 형식.

[씬별 요구사항]
S01_intro
- narration: “{date_iso} 한국증시 마감 요약입니다.”
- onscreen: “{date_dot} | 마감요약”

S02_close (지수/수급 중심, 업종 언급 금지)
- comment_txt 기반으로 지수/수급 방향만 정리. 업종 관련 문장 금지.
- onscreen: “KOSPI/KOSDAQ” 요약 2줄

S03_issues
- issues_txt에서 2~3개만 골라 '서술형'으로. 지수/업종/예탁금/종목 상세는 금지.
- onscreen: 이슈 키워드 1~2줄

S04_sector_kospi
- sector_txt 기반 코스피 강/약 업종 1개씩만.
- onscreen: “강세: …\\n약세: …”

S04_sector_kosdaq
- sector_txt 기반 코스닥 강/약 업종 1개씩만.
- onscreen: “강세: …\\n약세: …”

S05_top_kospi
- top_netbuy_json에서 코스피 기준: 외국인 매수 1위, 외국인 매도 1위, 기관 포커스 1개.
- narration: 종목명만(티커 금지)
- onscreen: 종목명(티커) 형태로 간결히 2줄

S05_top_kosdaq
- 코스닥 기준 동일.
- narration: 종목명만(티커 금지)
- onscreen: 종목명(티커) 2줄

S06_money
- money_txt에서 예탁금/신용 숫자가 있으면 반드시 포함.
- narration: 예탁금/신용 + “상세 표는 고정댓글 링크” + “투자 판단 책임은 본인”
- onscreen: “상세표: 고정댓글\\n예탁금/신용”

[최종 점검]
- scenes는 8개, id/순서 변경 금지.
- sec은 씬별 허용 범위 준수 + 총합 {TOTAL_MIN:.0f}~{TOTAL_MAX:.0f}초.
- narration에 6자리 숫자 등장하면 실패.
- 출력은 JSON만.
""".strip()

    return prompt


def validate_script(obj: Dict[str, Any]) -> Tuple[bool, str]:
    scenes = obj.get("scenes")
    if not isinstance(scenes, list) or len(scenes) != 8:
        return False, "scenes must be list of length 8"

    ids = [str(s.get("id", "")).strip() for s in scenes]
    if ids != EXPECTED_ORDER:
        return False, f"scene id/order mismatch: {ids}"

    total = 0.0
    for s in scenes:
        sid = str(s.get("id", ""))
        sec = float(s.get("sec", 0.0) or 0.0)
        total += sec

        mn, mx, _tg = SCENE_BANDS[sid]
        if not (mn <= sec <= mx):
            return False, f"sec out of band: {sid} sec={sec} allowed={mn}~{mx}"

        nar = str(s.get("narration", "") or "")
        if _TICKER_RE.search(nar) or _TICKER_PAREN_RE.search(nar):
            return False, f"ticker found in narration: {sid}"

        ons = str(s.get("onscreen", "") or "")
        if ons.count("\n") > 1:
            return False, f"onscreen >2 lines: {sid}"

    if not (TOTAL_MIN <= total <= TOTAL_MAX):
        return False, f"total sec out of band: total={total} allowed={TOTAL_MIN}~{TOTAL_MAX}"

    return True, ""


def call_gemini(prompt: str) -> str:
    model = genai.GenerativeModel(MODEL_NAME)
    resp = model.generate_content(prompt, generation_config={"temperature": TEMPERATURE})
    return (resp.text or "").strip()


def generate_script(payload: Dict[str, Any]) -> Dict[str, Any]:
    prompt = build_prompt(payload)
    last_err = ""
    for i in range(MAX_RETRY):
        log(f"Gemini 호출… ({i+1}/{MAX_RETRY}) model={MODEL_NAME}")
        t0 = time.time()
        raw = call_gemini(prompt)
        dt = time.time() - t0
        log(f"응답 수신 (elapsed={dt:.2f}s, len={len(raw)})")

        jtext = extract_json_object(raw)
        obj = json.loads(jtext)

        ok, err = validate_script(obj)
        if ok:
            return obj

        last_err = err
        log(f"[WARN] 검증 실패: {err}")

        prompt = prompt + "\n\n" + f"""
[재작성 요청]
이전 출력이 규칙 위반: {err}
- scenes 8개, id/순서 변경 금지
- sec/총합 밴드 준수
- narration 티커 금지
JSON만 다시 출력.
""".strip()

    raise RuntimeError(f"Gemini script generation failed: {last_err}")


def write_scene_txts(date_str: str, script: Dict[str, Any]) -> None:
    NARR_DIR.mkdir(parents=True, exist_ok=True)
    for s in script["scenes"]:
        sid = s["id"]
        narr = (s.get("narration") or "").rstrip() + "\n"
        cap  = (s.get("onscreen") or "").rstrip() + "\n"
        _atomic_write_text(NARR_DIR / f"{date_str}_{sid}_narr.txt", narr)
        _atomic_write_text(NARR_DIR / f"{date_str}_{sid}_cap.txt", cap)
    log(f"[DONE] txt saved -> {NARR_DIR}")


def main() -> int:
    base_dir = Path(REPORT_DIR)
    date_str = FORCE_DATE or pick_latest_complete_date(base_dir)

    log(f"run_date={date_str}")
    log(f"REPORT_DIR={base_dir.resolve()}")
    log(f"OUT_DIR={OUT_DIR.resolve()}")
    log(f"MODEL={MODEL_NAME}, TEMP={TEMPERATURE}")

    payload = load_inputs(date_str, base_dir)
    script = generate_script(payload)
    write_scene_txts(date_str, script)

    log("[DONE] narr_generate complete")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
