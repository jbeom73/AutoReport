# render_all_main.py
import os
import glob
from datetime import datetime

FORCE_DATE = "2025-12-16"  # 예: "2025-12-16" / 자동이면 None
BASE_DIR = r"D:\python\AutoReport\daily_reports"

from _render_common import validate_script_json_or_die

from render_S01_title import render as render_S01
from render_S02_index import render as render_S02
from render_S03_issues_flow import render as render_S03
from render_S04_sector import render as render_S04
from render_S05_top3 import render as render_S05
from render_S06_liquidity import render as render_S06


def _try_parse_date_key(s: str) -> str | None:
    s = (s or "").strip()
    try:
        if len(s) == 10 and s[4] == "-" and s[7] == "-":
            datetime.strptime(s, "%Y-%m-%d")
            return s
        if len(s) == 8 and s.isdigit():
            dt = datetime.strptime(s, "%Y%m%d")
            return dt.strftime("%Y-%m-%d")
    except Exception:
        return None
    return None


def auto_detect_latest_date(base_dir: str) -> str:
    patterns = [
        os.path.join(base_dir, "*_shorts_script_B.json"),
        os.path.join(base_dir, "*_voice.mp3"),
        os.path.join(base_dir, "*_1_comment.txt"),
    ]
    candidates: list[tuple[str, float]] = []
    for pat in patterns:
        for path in glob.glob(pat):
            fname = os.path.basename(path)
            date_part = fname.split("_", 1)[0]
            date_key = _try_parse_date_key(date_part)
            if date_key:
                try:
                    mtime = os.path.getmtime(path)
                except Exception:
                    mtime = 0.0
                candidates.append((date_key, mtime))
        if candidates:
            break
    if not candidates:
        raise FileNotFoundError(f"[AUTO-DATE] No date candidates in {base_dir}")
    candidates.sort(key=lambda x: (x[0], x[1]))
    return candidates[-1][0]


def main():
    os.makedirs(BASE_DIR, exist_ok=True)

    if FORCE_DATE is None:
        date_key = auto_detect_latest_date(BASE_DIR)
    else:
        date_key = _try_parse_date_key(FORCE_DATE)
        if not date_key:
            raise ValueError(f"FORCE_DATE 형식 오류: {FORCE_DATE}")

    # ===== STRICT 검증: JSON이 비정상이면 여기서 즉시 종료(렌더링 0장) =====
    script_json = os.path.join(BASE_DIR, f"{date_key}_shorts_script_B.json")
    validate_script_json_or_die(script_json)

    outs = []
    outs.append(render_S01(date_key, base_dir=BASE_DIR))
    outs.append(render_S02(date_key, base_dir=BASE_DIR))
    outs.append(render_S03(date_key, base_dir=BASE_DIR))
    outs.append(render_S04(date_key, base_dir=BASE_DIR))
    outs.append(render_S05(date_key, base_dir=BASE_DIR))
    outs.append(render_S06(date_key, base_dir=BASE_DIR))

    print(f"\n[DONE] Rendered assets for {date_key}:")
    for p in outs:
        print(" -", p)


if __name__ == "__main__":
    main()
