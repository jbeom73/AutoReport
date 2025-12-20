from __future__ import annotations

import asyncio
import json
import os
import re
import shutil
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Tuple, Optional




# ============================================================
# [USER CONFIG] ✅ 여기만 수정
# ============================================================

FORCE_DATE: Optional[str] = "2025-12-19"

BASE_DIR = Path(r"D:\python\AutoReport\YouTube")
NARR_DIR  = BASE_DIR / "narr"
AUDIO_DIR = BASE_DIR / "audio"
OUT_DIR   = BASE_DIR / "out"
TMP_DIR   = BASE_DIR / "_tmp"

# ✅ ffmpeg(winget) 절대경로
FFMPEG_EXE  = r"C:\Users\EOM\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-8.0.1-full_build\bin\ffmpeg.exe"
FFPROBE_EXE = r"C:\Users\EOM\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-8.0.1-full_build\bin\ffprobe.exe"


# TTS
VOICE = "ko-KR-InJoonNeural"
RATE = "+15%"
PAD_SEC = 0.10

# SRT 생성 여부
MAKE_SRT_NARR = True
MAKE_SRT_CAP = True

# 오디오 합본 생성 여부
MERGE_AUDIO = True

# 영상 생성 여부
MAKE_VIDEO = True

# 이미지 폴더 / 파일명 매핑(네 렌더러 출력에 맞게 여기만 맞추면 됨)
IMG_DIR = Path(r"D:\python\AutoReport\YouTube")

SCENE_IMAGE_NAME = {
    "S01_intro":        "{date}_S01_title.png",
    "S02_close":        "{date}_S02_index.png",
    "S03_issues":       "{date}_S03_issues.png",
    "S04_sector_kospi": "{date}_S04_sector-KOSPI.png",
    "S04_sector_kosdaq":"{date}_S04_sector-KOSDAQ.png",
    "S05_top_kospi":    "{date}_S05_top3-KOSPI.png",
    "S05_top_kosdaq":   "{date}_S05_top3-KOSDAQ.png",
    "S06_money":        "{date}_S06_liquidity.png",
}

# 출력 영상 스펙
W, H = 1080, 1920
FPS = 30

# ============================================================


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

# mp3 duration
try:
    from mutagen.mp3 import MP3  # type: ignore
except Exception:
    MP3 = None


def log(msg: str) -> None:
    now = datetime.now().strftime("%H:%M:%S")
    print(f"[{now}] {msg}", flush=True)


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(str(tmp), str(path))


def _read_text(p: Path) -> str:
    return p.read_text(encoding="utf-8", errors="ignore").strip()


def pick_latest_date_from_narr(narr_dir: Path) -> str:
    # 예: 2025-12-17_S01_intro_narr.txt
    dates = []
    for p in narr_dir.glob("*_S01_intro_narr.txt"):
        m = re.match(r"^(\d{4}-\d{2}-\d{2})_S01_intro_narr\.txt$", p.name)
        if m:
            dates.append(m.group(1))
    return max(dates) if dates else datetime.now().strftime("%Y-%m-%d")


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
    # fallback (길이 측정 실패)
    return -1.0


def _srt_time(sec: float) -> str:
    ms = int(round(max(0.0, sec) * 1000))
    hh = ms // 3600000
    ms %= 3600000
    mm = ms // 60000
    ms %= 60000
    ss = ms // 1000
    ms %= 1000
    return f"{hh:02d}:{mm:02d}:{ss:02d},{ms:03d}"


def build_srt(timeline: Dict, field: str) -> str:
    out = []
    idx = 1
    for it in timeline.get("items", []):
        text = (it.get(field) or "").strip()
        if not text:
            continue
        out.append(
            f"{idx}\n{_srt_time(float(it['t0']))} --> {_srt_time(float(it['t1']))}\n{text}\n"
        )
        idx += 1
    return "\n".join(out).strip() + "\n"


def _which_ffmpeg() -> str:
    if FFMPEG_EXE and Path(FFMPEG_EXE).exists():
        return FFMPEG_EXE
    return shutil.which("ffmpeg") or ""


def ensure_scene_inputs(date_str: str) -> Tuple[Dict[str, str], Dict[str, str]]:
    """
    씬별 narr/cap txt 존재 확인 + 로드
    """
    narr_map: Dict[str, str] = {}
    cap_map: Dict[str, str] = {}

    for sid in EXPECTED_ORDER:
        p_narr = NARR_DIR / f"{date_str}_{sid}_narr.txt"
        p_cap = NARR_DIR / f"{date_str}_{sid}_cap.txt"
        if not p_narr.exists():
            raise FileNotFoundError(f"missing narr txt: {p_narr}")
        if not p_cap.exists():
            raise FileNotFoundError(f"missing cap txt: {p_cap}")
        narr_map[sid] = _read_text(p_narr)
        cap_map[sid] = _read_text(p_cap)

    return narr_map, cap_map


def generate_scene_mp3_and_timeline(date_str: str, narr_map: Dict[str, str], cap_map: Dict[str, str]) -> Dict:
    AUDIO_DIR.mkdir(parents=True, exist_ok=True)

    items = []
    t = 0.0

    for sid in EXPECTED_ORDER:
        txt = _normalize_for_tts(narr_map.get(sid, ""))
        mp3 = AUDIO_DIR / f"{date_str}_{sid}.mp3"

        if txt:
            asyncio.run(_edge_tts_save_mp3(txt, mp3, voice=VOICE, rate=RATE))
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
            "narration": narr_map.get(sid, ""),
            "onscreen": cap_map.get(sid, ""),
        })
        t = t1 + PAD_SEC

        log(f"[TTS] {sid}: {dur:.3f}s -> {mp3.name}")

    total = max(0.0, t - PAD_SEC) if items else 0.0
    timeline = {
        "date": date_str,
        "voice": VOICE,
        "rate": RATE,
        "pad_sec": PAD_SEC,
        "total_sec": round(total, 3),
        "items": items,
    }

    _atomic_write_text(BASE_DIR / f"{date_str}_timeline.json", json.dumps(timeline, ensure_ascii=False, indent=2))
    log(f"[DONE] timeline -> {BASE_DIR / f'{date_str}_timeline.json'}")
    return timeline


def merge_audio_mp3(date_str: str, timeline: Dict) -> Path:
    ffmpeg = _which_ffmpeg()
    if not ffmpeg:
        raise RuntimeError("ffmpeg를 찾지 못했습니다. (MERGE_AUDIO=True 인데 ffmpeg 없음)")

    TMP_DIR.mkdir(parents=True, exist_ok=True)
    concat_list = TMP_DIR / f"{date_str}_audio_concat.txt"

    lines = []
    for it in timeline["items"]:
        p = Path(it["mp3"])
        if p.exists() and p.stat().st_size > 0:
            lines.append(f"file '{p.as_posix()}'")

    _atomic_write_text(concat_list, "\n".join(lines) + "\n")

    out_mp3 = OUT_DIR / f"{date_str}_voice_merged.mp3"
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    cmd = [ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", str(concat_list), "-c", "copy", str(out_mp3)]
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if p.returncode != 0:
        err = p.stderr.decode("utf-8", errors="ignore")
        raise RuntimeError(f"ffmpeg audio concat failed:\n{err}")

    log(f"[DONE] merged audio -> {out_mp3}")
    return out_mp3


def build_video_from_images(date_str: str, timeline: Dict, merged_audio: Optional[Path]) -> Path:
    ffmpeg = _which_ffmpeg()
    if not ffmpeg:
        raise RuntimeError("ffmpeg를 찾지 못했습니다. (MAKE_VIDEO=True 인데 ffmpeg 없음)")

    TMP_DIR.mkdir(parents=True, exist_ok=True)
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    # 1) 씬별 이미지 존재 확인 + 씬별 비디오 조각 생성
    seg_paths: List[Path] = []
    for it in timeline["items"]:
        sid = it["id"]
        dur = float(it["duration_sec"])
        if dur <= 0:
            dur = 0.2  # 안전값

        name_tpl = SCENE_IMAGE_NAME.get(sid)
        if not name_tpl:
            raise KeyError(f"SCENE_IMAGE_NAME missing key: {sid}")
        img = IMG_DIR / name_tpl.format(date=date_str)
        if not img.exists():
            raise FileNotFoundError(f"missing image for {sid}: {img}")

        seg = TMP_DIR / f"{date_str}_{sid}.mp4"

        # 이미지 → 1080x1920 맞춤(비율 유지 + pad)
        vf = f"scale={W}:{H}:force_original_aspect_ratio=decrease,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2,format=yuv420p"
        cmd = [
            ffmpeg, "-y",
            "-loop", "1",
            "-t", f"{dur:.3f}",
            "-i", str(img),
            "-r", str(FPS),
            "-vf", vf,
            "-c:v", "libx264",
            "-pix_fmt", "yuv420p",
            "-movflags", "+faststart",
            str(seg),
        ]
        p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if p.returncode != 0:
            err = p.stderr.decode("utf-8", errors="ignore")
            raise RuntimeError(f"ffmpeg segment failed ({sid}):\n{err}")

        seg_paths.append(seg)
        log(f"[VID] segment -> {seg.name} ({dur:.2f}s)")

    # 2) 비디오 조각 concat
    concat_list = TMP_DIR / f"{date_str}_video_concat.txt"
    _atomic_write_text(concat_list, "\n".join([f"file '{p.as_posix()}'" for p in seg_paths]) + "\n")

    video_no_audio = TMP_DIR / f"{date_str}_video_no_audio.mp4"
    cmd = [ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", str(concat_list), "-c", "copy", str(video_no_audio)]
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if p.returncode != 0:
        err = p.stderr.decode("utf-8", errors="ignore")
        raise RuntimeError(f"ffmpeg video concat failed:\n{err}")

    # 3) 오디오 붙여서 최종 mp4
    out_mp4 = OUT_DIR / f"{date_str}_shorts.mp4"
    if merged_audio and merged_audio.exists():
        cmd = [
            ffmpeg, "-y",
            "-i", str(video_no_audio),
            "-i", str(merged_audio),
            "-c:v", "copy",
            "-c:a", "aac",
            "-shortest",
            "-movflags", "+faststart",
            str(out_mp4),
        ]
    else:
        # 오디오 없이도 mp4 생성
        cmd = [
            ffmpeg, "-y",
            "-i", str(video_no_audio),
            "-c:v", "copy",
            "-movflags", "+faststart",
            str(out_mp4),
        ]
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if p.returncode != 0:
        err = p.stderr.decode("utf-8", errors="ignore")
        raise RuntimeError(f"ffmpeg mux failed:\n{err}")

    log(f"[DONE] mp4 -> {out_mp4}")
    return out_mp4


def main() -> int:
    date_str = FORCE_DATE or pick_latest_date_from_narr(NARR_DIR)

    log(f"run_date={date_str}")
    log(f"NARR_DIR={NARR_DIR}")
    log(f"IMG_DIR={IMG_DIR}")
    log(f"OUT_DIR={OUT_DIR}")

    # 1) txt 로드
    narr_map, cap_map = ensure_scene_inputs(date_str)

    # 2) mp3 + timeline
    timeline = generate_scene_mp3_and_timeline(date_str, narr_map, cap_map)

    # 3) srt
    if MAKE_SRT_NARR:
        _atomic_write_text(OUT_DIR / f"{date_str}_narr.srt", build_srt(timeline, "narration"))
        log(f"[DONE] srt(narr) -> {OUT_DIR / f'{date_str}_narr.srt'}")
    if MAKE_SRT_CAP:
        _atomic_write_text(OUT_DIR / f"{date_str}_cap.srt", build_srt(timeline, "onscreen"))
        log(f"[DONE] srt(cap)  -> {OUT_DIR / f'{date_str}_cap.srt'}")

    # 4) merged audio
    merged_audio = None
    if MERGE_AUDIO:
        merged_audio = merge_audio_mp3(date_str, timeline)

    # 5) mp4
    if MAKE_VIDEO:
        build_video_from_images(date_str, timeline, merged_audio)

    log("[DONE] narr_make_video complete")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
