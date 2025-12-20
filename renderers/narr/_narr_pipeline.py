from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import shutil
import subprocess
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import google.generativeai as genai

from secret_config import GEMINI_API_KEY
from config import REPORT_DIR  # 기존 프로젝트


# ============================================================
# [USER CONFIG] ✅ 여기만 수정
# ============================================================

FORCE_DATE: Optional[str] = "2025-12-17"  # 자동이면 None 또는 ""

# 입력 파일들 (REPORT_DIR 기준)
IN_COMMENT = "{date}_1_comment.txt"
IN_ISSUES  = "{date}_2_issues.txt"
IN_SECTOR  = "{date}_4_sector_summary.txt"
IN_MONEY   = "{date}_5_deposit_credit.txt"
IN_TOPJSON = "{date}_3_top_netbuy.json"

# 출력(사용자 요청: txt들은 YouTube로)
OUT_DIR = Path(r"D:\python\AutoReport\YouTube")
NARR_DIR = OUT_DIR / "narr"
AUDIO_DIR = OUT_DIR / "audio"

# Gemini 기본값(명령행에서 --model로 덮어씀)
DEFAULT_MODEL_NAME = "gemini-2.5-flash"
DEFAULT_TEMPERATURE = 0.35
MAX_RETRY = 3

# 75초 목표(soft)
TOTAL_TARGET = 75.0
TOTAL_MIN = 68.0
TOTAL_MAX = 85.0

SCENE_BANDS = {
    "S01_intro":        (2.0, 4.0, 3.0),
    "S02_close":        (10.0, 16.0, 13.0),
    "S03_issues":       (11.0, 17.0, 14.0),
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

# TTS 기본값(명령행에서 --voice/--rate로 덮어씀)
DEFAULT_VOICE = "ko-KR-InJoonNeural"
DEFAULT_RATE = "+0%"
PAD_SEC = 0.10

FFMPEG_EXE = ""  # 비우면 PATH에서 찾음

# ============================================================


# ---------- optional mp3 duration ----------
try:
    from mutagen.mp3 import MP3  # type: ignore
except Exception:
    MP3 = None


@dataclass
class Scene:
    id: str
    sec: float
    narration: str
    onscreen: str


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
너는 유튜브 쇼츠 “한국증시 마감 요약”의 '씬별 대사'를 만드는 역할이다.
입력은 텍스트 4개와 종목 JSON 1개다.
출력은 반드시 JSON 하나로만 반환해라. (추가 텍스트/설명/마크다운/코드블록 금지)

[목표 길이]
- 총 길이 목표: {TOTAL_TARGET:.0f}초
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
    {{"id":"S03_issues",        "sec":14.0,"narration":"...","onscreen":"..."}},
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
- issues_txt에서 1~2개만 골라 '서술형'으로. 지수/업종/예탁금/종목 상세는 금지.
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


def call_gemini(prompt: str, model_name: str, temperature: float) -> str:
    model = genai.GenerativeModel(model_name)
    resp = model.generate_content(prompt, generation_config={"temperature": temperature})
    return (resp.text or "").strip()


def generate_script(payload: Dict[str, Any], model_name: str, temperature: float) -> Dict[str, Any]:
    prompt = build_prompt(payload)
    last_err = ""
    for i in range(MAX_RETRY):
        log(f"Gemini 대사 생성 호출… ({i+1}/{MAX_RETRY}) model={model_name}")
        t0 = time.time()
        raw = call_gemini(prompt, model_name=model_name, temperature=temperature)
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
    log(f"[DONE] scene txt saved -> {NARR_DIR}")


# ---------------- (옵션) TTS / timeline / srt / merge ----------------

def _normalize_for_tts(text: str) -> str:
    t = (text or "").strip()
    t = t.replace("\r", " ").replace("\n", " ")
    t = re.sub(r"\s+", " ", t).strip()
    return t


async def _edge_tts_save_mp3(text: str, out_mp3: Path, voice: str, rate: str) -> None:
    import edge_tts  # pip install edge-tts
    communicate = edge_tts.Communicate(text=text, voice=voice, rate=rate)
    await communicate.save(str(out_mp3))


def get_mp3_duration_sec(mp3_path: Path) -> float:
    if not mp3_path.exists() or mp3_path.stat().st_size == 0:
        return 0.0
    if MP3 is not None:
        try:
            return float(MP3(str(mp3_path)).info.length)
        except Exception:
            pass
    return -1.0


def make_scene_mp3_and_timeline(date_str: str, script: Dict[str, Any], voice: str, rate: str) -> Dict[str, Any]:
    AUDIO_DIR.mkdir(parents=True, exist_ok=True)

    items = []
    t = 0.0
    for s in script["scenes"]:
        sid = s["id"]
        narr = _normalize_for_tts(s.get("narration") or "")
        mp3 = AUDIO_DIR / f"{date_str}_{sid}.mp3"

        if narr:
            asyncio.run(_edge_tts_save_mp3(narr, mp3, voice=voice, rate=rate))
            dur = get_mp3_duration_sec(mp3)
        else:
            mp3.write_bytes(b"")
            dur = 0.0

        t0 = t
        t1 = t0 + max(0.0, float(dur))
        items.append({
            "id": sid,
            "mp3": str(mp3),
            "t0": round(t0, 3),
            "t1": round(t1, 3),
            "duration_sec": round(float(dur), 3),
            "narration": s.get("narration",""),
            "onscreen": s.get("onscreen",""),
        })
        t = t1 + PAD_SEC
        log(f"[TTS] {sid}: {dur:.3f}s -> {mp3.name}")

    total = max(0.0, t - PAD_SEC) if items else 0.0
    timeline = {
        "date": date_str,
        "voice": voice,
        "rate": rate,
        "pad_sec": PAD_SEC,
        "total_sec": round(total, 3),
        "items": items,
    }
    _atomic_write_text(OUT_DIR / f"{date_str}_timeline.json", json.dumps(timeline, ensure_ascii=False, indent=2))
    log(f"[DONE] timeline saved -> {OUT_DIR / f'{date_str}_timeline.json'}")
    return timeline


def _srt_time(sec: float) -> str:
    ms = int(round(max(0.0, sec) * 1000))
    hh = ms // 3600000
    ms %= 3600000
    mm = ms // 60000
    ms %= 60000
    ss = ms // 1000
    ms %= 1000
    return f"{hh:02d}:{mm:02d}:{ss:02d},{ms:03d}"


def build_srt(timeline: Dict[str, Any], field: str) -> str:
    out = []
    idx = 1
    for it in timeline.get("items", []):
        text = (it.get(field) or "").strip()
        if not text:
            continue
        out.append(f"{idx}\n{_srt_time(float(it['t0']))} --> {_srt_time(float(it['t1']))}\n{text}\n")
        idx += 1
    return "\n".join(out).strip() + "\n"


def _which_ffmpeg() -> str:
    if FFMPEG_EXE and Path(FFMPEG_EXE).exists():
        return FFMPEG_EXE
    return shutil.which("ffmpeg") or ""


def merge_mp3(date_str: str, timeline: Dict[str, Any]) -> None:
    ffmpeg = _which_ffmpeg()
    if not ffmpeg:
        raise RuntimeError("ffmpeg를 찾지 못했습니다. (PATH 또는 FFMPEG_EXE 설정)")

    concat_list = AUDIO_DIR / f"{date_str}_concat.txt"
    lines = []
    for it in timeline["items"]:
        p = Path(it["mp3"])
        if p.exists() and p.stat().st_size > 0:
            lines.append(f"file '{p.as_posix()}'")
    _atomic_write_text(concat_list, "\n".join(lines) + "\n")

    out_mp3 = OUT_DIR / f"{date_str}_voice_merged.mp3"
    cmd = [ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", str(concat_list), "-c", "copy", str(out_mp3)]
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if p.returncode != 0:
        err = p.stderr.decode("utf-8", errors="ignore")
        raise RuntimeError(f"ffmpeg concat failed:\n{err}")
    log(f"[DONE] merged mp3 -> {out_mp3}")


# ---------------- main ----------------

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default="", help="YYYY-MM-DD (비우면 FORCE_DATE 또는 최신 완성 날짜)")
    ap.add_argument("--model", default=DEFAULT_MODEL_NAME)
    ap.add_argument("--temp", type=float, default=DEFAULT_TEMPERATURE)

    ap.add_argument("--tts", action="store_true", help="(옵션) 씬별 mp3 + timeline 생성")
    ap.add_argument("--srt_narr", action="store_true", help="(옵션) narration.srt 생성 (tts 필요)")
    ap.add_argument("--srt_cap", action="store_true", help="(옵션) cap.srt 생성 (tts 필요)")
    ap.add_argument("--merge_mp3", action="store_true", help="(옵션) 씬 mp3 합치기 (tts 필요, ffmpeg 필요)")

    ap.add_argument("--voice", default=DEFAULT_VOICE)
    ap.add_argument("--rate", default=DEFAULT_RATE)
    args = ap.parse_args()

    base_dir = Path(REPORT_DIR)
    date_str = FORCE_DATE or (args.date.strip() if args.date.strip() else pick_latest_complete_date(base_dir))

    log(f"run_date={date_str}")
    log(f"REPORT_DIR={base_dir.resolve()}")
    log(f"OUT_DIR={OUT_DIR.resolve()}")
    log(f"MODEL={args.model}, TEMP={args.temp}")

    payload = load_inputs(date_str, base_dir)

    # ✅ Gemini로 대사/자막 생성
    script = generate_script(payload, model_name=args.model, temperature=float(args.temp))

    # ✅ JSON 저장 안 함. 바로 txt로만 쪼갬.
    write_scene_txts(date_str, script)

    # ---- 옵션 처리 ----
    if args.tts:
        timeline = make_scene_mp3_and_timeline(date_str, script, voice=args.voice, rate=args.rate)

        if args.srt_narr:
            _atomic_write_text(OUT_DIR / f"{date_str}_narr.srt", build_srt(timeline, "narration"))
            log(f"[DONE] srt(narr) -> {OUT_DIR / f'{date_str}_narr.srt'}")

        if args.srt_cap:
            _atomic_write_text(OUT_DIR / f"{date_str}_cap.srt", build_srt(timeline, "onscreen"))
            log(f"[DONE] srt(cap)  -> {OUT_DIR / f'{date_str}_cap.srt'}")

        if args.merge_mp3:
            merge_mp3(date_str, timeline)

    log("[DONE] narration pipeline complete")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
