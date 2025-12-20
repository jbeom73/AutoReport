# render_S03_issues_flow.py
from __future__ import annotations

import re
import json
import sys
from pathlib import Path
from datetime import datetime
from typing import List, Tuple, Optional

from PIL import Image, ImageDraw, ImageFont, ImageFilter


# ============================================================
# ✅ config.py import (renderers/ 안에서 실행해도 되게 루트 추가)
# ============================================================
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from config import BASE_DIR, REPORT_DIR  # noqa: E402


# ============================================================
# [USER CONFIG] ✅ 설정은 여기만
# ============================================================

# 날짜 고정(인자 없을 때). None/"" 이면 자동 최신 파일 날짜 사용
FORCE_DATE: Optional[str] = "2025-12-19"

# 캔버스/SAFE (변경 금지)
W, H = 1080, 1920
SAFE = (90, 300, 990, 1670)

# ✅ 입력/출력
ISSUES_JSON_NAME = "{date}_2_issues_s03.json"

YOUTUBE_DIR = BASE_DIR / "YouTube"
BASE_IMG_PRIMARY = YOUTUBE_DIR / "S03_body_BASE_1080X1920.png"
BASE_IMG_FALLBACK = YOUTUBE_DIR / "S02_body_BASE_1080X1920.png"

OUT_DIR = YOUTUBE_DIR
OUT_NAME = "{date}_S03_issues.png"

# ------------------------------------------------------------
# ✅ HEADER DATE (우측 상단 날짜: S02/S04와 동일 컨셉)
# ------------------------------------------------------------
HEADER_DATE_ENABLED = True
HEADER_DATE_FORMAT = "YY.MM.DD"
HEADER_DATE_FS = 50
HEADER_DATE_X_RIGHT = SAFE[2]          # SAFE 우측 정렬
HEADER_DATE_RIGHT_MARGIN = 0
HEADER_DATE_Y = 135
HEADER_DATE_FILL = (238, 238, 242, 235)
HEADER_DATE_SHADOW = (0, 0, 0, 120)
HEADER_DATE_SHADOW_DXY = (2, 2)

# ------------------------------------------------------------
# ✅ TITLE (S02/S04 동일 배너 + 동일 위치/크기)
# ------------------------------------------------------------
RENDER_TITLE = True
TITLE_TEXT = "데일리 증시 이슈"
TITLE_SUBTEXT = ""  # 필요 시 부제

# ✅ S04와 동일한 높이/라운드/패딩
TITLE_H = 150
TITLE_RADIUS = 30
TITLE_PAD_X = 26
TITLE_GAP_AFTER = 40

TITLE_FONT = 56
TITLE_SUB_FONT = 30
TITLE_MIN = 20

# ✅ 제목이 미세하게 쏠리면 조정
TITLE_TEXT_Y_NUDGE = 0

# ------------------------------------------------------------
# Cards
# ------------------------------------------------------------
MAX_CARDS_RENDER = 4

CARD_H = 210
CARD_RADIUS = 30
CARD_BORDER_W = 2
CARD_PAD_X = 28
CARD_PAD_Y = 22

TITLE_TO_DETAIL_GAP = 26
DETAIL_LINE_GAP = 12

# 레이아웃
SIDE_INSET = 0
TOP_PAD = 14                 # ✅ 타이틀이 SAFE 상단에서 시작되는 패딩(S04와 동일 감각)
BOTTOM_RESERVE = 200
GAP_BETWEEN_CARDS_3 = 34
GAP_BETWEEN_CARDS_4 = 26

# 카드 폰트
FONT_TITLE = 44
FONT_DETAIL = 38
FONT_MIN = 22

# 색
COL_TEXT_MAIN = (255, 255, 255, 255)
COL_TEXT_SUB = (235, 240, 248, 255)

COL_CARD_FILL_BASE = (12, 16, 26, 185)
SHADOW_LAYERS = [(0, 10, 34), (0, 18, 18)]

ACCENTS = [
    (120, 170, 255, 255),  # blue
    (255, 195, 110, 255),  # amber
    (190, 135, 255, 255),  # purple
    (120, 230, 200, 255),  # mint
]
ACCENT_W = 10
ACCENT_TINT_STRENGTH = 0.11

STROKE_W_FALLBACK = 2


# ============================================================
# Fonts
# ============================================================
FONT_REG_CANDIDATES = [
    r"C:\Windows\Fonts\malgun.ttf",
    r"C:\Windows\Fonts\malgunsl.ttf",
    r"C:\Windows\Fonts\arial.ttf",
]
FONT_BOLD_CANDIDATES = [
    r"C:\Windows\Fonts\malgunbd.ttf",
    r"C:\Windows\Fonts\malgun.ttf",
    r"C:\Windows\Fonts\arialbd.ttf",
    r"C:\Windows\Fonts\arial.ttf",
]


def log(msg: str) -> None:
    now = datetime.now().strftime("%H:%M:%S")
    print(f"[{now}] {msg}", flush=True)


def _read_text(p: Path) -> str:
    return p.read_text(encoding="utf-8", errors="ignore")


def _strip_json_fences(s: str) -> str:
    t = (s or "").strip()
    if t.startswith("```"):
        t = re.sub(r"^```[a-zA-Z0-9_-]*\s*\n", "", t)
        t = re.sub(r"\n```$", "", t).strip()
    return t


def load_json(path: Path) -> dict:
    raw = _strip_json_fences(_read_text(path))
    return json.loads(raw)


def pick_latest_date_by_issues_json(base_dir: str | Path) -> Optional[str]:
    base = Path(base_dir)
    dates: List[str] = []
    for p in base.glob("*_2_issues_s03.json"):
        m = re.match(r"^(\d{4}-\d{2}-\d{2})_2_issues_s03\.json$", p.name)
        if m:
            dates.append(m.group(1))
    return max(dates) if dates else None


def try_load_font(path_candidates: List[str], size: int) -> ImageFont.FreeTypeFont:
    for fp in path_candidates:
        p = Path(fp)
        if p.exists():
            return ImageFont.truetype(str(p), size=size)
    return ImageFont.load_default()


def get_font(size: int, bold: bool) -> ImageFont.FreeTypeFont:
    return try_load_font(FONT_BOLD_CANDIDATES if bold else FONT_REG_CANDIDATES, size=size)


def measure_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont) -> Tuple[int, int]:
    bbox = draw.textbbox((0, 0), text, font=font, stroke_width=0)
    return int(bbox[2] - bbox[0]), int(bbox[3] - bbox[1])


def fit_font_single_line(
    draw: ImageDraw.ImageDraw,
    text: str,
    max_w: int,
    start_size: int,
    min_size: int,
    bold: bool,
) -> ImageFont.FreeTypeFont:
    s = start_size
    while s >= min_size:
        f = get_font(s, bold=bold)
        w, _ = measure_text(draw, text, f)
        if w <= max_w:
            return f
        s -= 2
    return get_font(min_size, bold=bold)


def wrap_text_to_width(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.FreeTypeFont,
    max_w: int,
    max_lines: int,
) -> List[str]:
    t = re.sub(r"\s+", " ", (text or "").strip())
    if not t:
        return []

    words = t.split(" ")
    lines: List[str] = []
    cur = ""
    for w in words:
        trial = w if not cur else f"{cur} {w}"
        tw, _ = measure_text(draw, trial, font)
        if tw <= max_w:
            cur = trial
            continue
        if cur:
            lines.append(cur)
            cur = w
        else:
            cur = w
        if len(lines) >= max_lines:
            break
    if len(lines) < max_lines and cur:
        lines.append(cur)

    if lines:
        last = lines[-1]
        while last and measure_text(draw, last + "…", font)[0] > max_w:
            last = last[:-1].rstrip()
        if last != lines[-1]:
            lines[-1] = (last + "…") if last else "…"

    return lines[:max_lines]


def draw_text_strong(
    draw: ImageDraw.ImageDraw,
    xy: Tuple[int, int],
    text: str,
    font: ImageFont.FreeTypeFont,
    fill: Tuple[int, int, int, int],
    bold_font_used: bool,
) -> None:
    sw = 0 if bold_font_used else STROKE_W_FALLBACK
    draw.text(xy, text, font=font, fill=fill, stroke_width=sw, stroke_fill=fill)


def _clamp255(x: int) -> int:
    return 0 if x < 0 else 255 if x > 255 else x


def _mix_rgb(a: Tuple[int, int, int], b: Tuple[int, int, int], t: float) -> Tuple[int, int, int]:
    t = max(0.0, min(1.0, t))
    return (
        _clamp255(int(a[0] * (1 - t) + b[0] * t)),
        _clamp255(int(a[1] * (1 - t) + b[1] * t)),
        _clamp255(int(a[2] * (1 - t) + b[2] * t)),
    )


def _tint_color(
    base_rgba: Tuple[int, int, int, int],
    accent_rgba: Tuple[int, int, int, int],
    strength: float
) -> Tuple[int, int, int, int]:
    br, bg, bb, ba = base_rgba
    ar, ag, ab, _ = accent_rgba
    s = max(0.0, min(1.0, strength))
    r = int(br * (1 - s) + ar * s)
    g = int(bg * (1 - s) + ag * s)
    b = int(bb * (1 - s) + ab * s)
    return (r, g, b, ba)


def _draw_soft_shadow(draw: ImageDraw.ImageDraw, box: Tuple[int, int, int, int], radius: int, layers: List[Tuple[int, int, int]]) -> None:
    x0, y0, x1, y1 = box
    for dx, dy, a in layers:
        sb = (x0 + dx, y0 + dy, x1 + dx, y1 + dy)
        draw.rounded_rectangle(sb, radius=radius, fill=(0, 0, 0, a), outline=None, width=0)


def _rounded_mask(size: Tuple[int, int], radius: int) -> Image.Image:
    w, h = size
    m = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(m)
    d.rounded_rectangle((0, 0, w - 1, h - 1), radius=radius, fill=255)
    return m


def _vertical_gradient(size: Tuple[int, int], top_rgba: Tuple[int, int, int, int], bot_rgba: Tuple[int, int, int, int]) -> Image.Image:
    w, h = size
    grad = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    px = grad.load()
    for y in range(h):
        t = 0 if h <= 1 else y / (h - 1)
        r = int(top_rgba[0] * (1 - t) + bot_rgba[0] * t)
        g = int(top_rgba[1] * (1 - t) + bot_rgba[1] * t)
        b = int(top_rgba[2] * (1 - t) + bot_rgba[2] * t)
        a = int(top_rgba[3] * (1 - t) + bot_rgba[3] * t)
        for x in range(w):
            px[x, y] = (r, g, b, a)
    return grad


def _alpha_composite_with_mask(dst: Image.Image, src: Image.Image, xy: Tuple[int, int], mask_l: Image.Image) -> None:
    tmp = Image.new("RGBA", src.size, (0, 0, 0, 0))
    tmp.paste(src, (0, 0), mask_l)
    dst.alpha_composite(tmp, xy)


# ============================================================
# Header date (S02/S04 동일)
# ============================================================
def fmt_date_header(date_str: str, fmt: str = "YY.MM.DD") -> str:
    y, m, d = date_str.split("-")
    if fmt.upper() == "YYYY.MM.DD":
        return f"{y}.{m}.{d}"
    return f"{y[2:]}.{m}.{d}"


def draw_header_date(img: Image.Image, date_str: str) -> None:
    if not HEADER_DATE_ENABLED:
        return
    draw = ImageDraw.Draw(img)
    text = fmt_date_header(date_str, HEADER_DATE_FORMAT)
    f = get_font(int(HEADER_DATE_FS), bold=True)

    x_right = int(HEADER_DATE_X_RIGHT - HEADER_DATE_RIGHT_MARGIN)
    y = int(HEADER_DATE_Y)

    tw = draw.textlength(text, font=f)
    x = int(x_right - tw)

    dx, dy = HEADER_DATE_SHADOW_DXY
    draw.text((x + dx, y + dy), text, font=f, fill=HEADER_DATE_SHADOW)
    draw.text((x, y), text, font=f, fill=HEADER_DATE_FILL)


# ============================================================
# Title banner (S02/S04 동일 배너)
# ============================================================
def draw_title_banner(base_img: Image.Image, box: Tuple[int, int, int, int]) -> None:
    x0, y0, x1, y1 = box
    bw = max(1, x1 - x0)
    bh = max(1, y1 - y0)

    banner = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    px = banner.load()
    left = (16, 45, 95, 150)
    right = (35, 95, 200, 165)
    for x in range(bw):
        t = 0 if bw <= 1 else x / (bw - 1)
        r = int(left[0] * (1 - t) + right[0] * t)
        g = int(left[1] * (1 - t) + right[1] * t)
        b = int(left[2] * (1 - t) + right[2] * t)
        a = int(left[3] * (1 - t) + right[3] * t)
        for y in range(bh):
            px[x, y] = (r, g, b, a)

    hi_h = max(1, int(bh * 0.55))
    hi = _vertical_gradient((bw, hi_h), (255, 255, 255, 45), (255, 255, 255, 0))
    banner.alpha_composite(hi, (0, 0))

    mask = _rounded_mask((bw, bh), TITLE_RADIUS)

    shadow = Image.new("RGBA", (bw, bh), (0, 0, 0, 180))
    shadow_mask = mask.filter(ImageFilter.GaussianBlur(radius=10))
    _alpha_composite_with_mask(base_img, shadow, (x0 + 0, y0 + 12), shadow_mask)

    _alpha_composite_with_mask(base_img, banner, (x0, y0), mask)

    d = ImageDraw.Draw(base_img)
    inset = 2
    d.rounded_rectangle(
        (x0 + inset, y0 + inset, x1 - inset, y1 - inset),
        radius=max(1, TITLE_RADIUS - inset),
        outline=(255, 255, 255, 40),
        width=1,
    )
    d.rounded_rectangle(
        (x0, y0, x1, y1),
        radius=TITLE_RADIUS,
        outline=(210, 225, 245, 90),
        width=2,
    )


def draw_title_block(base_img: Image.Image, draw: ImageDraw.ImageDraw, box: Tuple[int, int, int, int]) -> None:
    # 배너 + 텍스트
    x0, y0, x1, y1 = box

    draw_title_banner(base_img, box)

    inner_x0 = x0 + TITLE_PAD_X
    inner_x1 = x1 - TITLE_PAD_X
    inner_w = inner_x1 - inner_x0

    f_title = fit_font_single_line(draw, TITLE_TEXT, inner_w, TITLE_FONT, TITLE_MIN, bold=True)
    bold_used = Path(FONT_BOLD_CANDIDATES[0]).exists()

    # bbox 기반 중앙 정렬(쏠림 방지)
    bbox = draw.textbbox((0, 0), TITLE_TEXT, font=f_title)
    tw = bbox[2] - bbox[0]
    bias = (bbox[1] + bbox[3]) / 2
    cx = (x0 + x1) / 2
    cy = (y0 + y1) / 2

    tx = int(cx - tw / 2)
    ty = int(cy - bias + TITLE_TEXT_Y_NUDGE)

    draw.text((tx + 2, ty + 2), TITLE_TEXT, font=f_title, fill=(0, 0, 0, 120))
    draw_text_strong(draw, (tx, ty), TITLE_TEXT, f_title, (255, 255, 255, 255), bold_used)

    if TITLE_SUBTEXT.strip():
        f_sub = get_font(TITLE_SUB_FONT, bold=False)
        sw, sh = measure_text(draw, TITLE_SUBTEXT, f_sub)
        sx = int((x0 + x1) / 2 - sw / 2)
        sy = min(y1 - 22 - sh, ty + int(f_title.size * 0.95))
        draw.text((sx, sy), TITLE_SUBTEXT, font=f_sub, fill=(245, 248, 255, 215))


# ============================================================
# Cards
# ============================================================
def draw_card(draw: ImageDraw.ImageDraw, box: Tuple[int, int, int, int], accent: Tuple[int, int, int, int]) -> None:
    _draw_soft_shadow(draw, box, CARD_RADIUS, SHADOW_LAYERS)

    fill = _tint_color(COL_CARD_FILL_BASE, accent, ACCENT_TINT_STRENGTH)
    draw.rounded_rectangle(box, radius=CARD_RADIUS, fill=fill, outline=None, width=0)

    base_rgb = (fill[0], fill[1], fill[2])
    border_rgb = _mix_rgb(base_rgb, (255, 255, 255), 0.10)
    border_rgba = (border_rgb[0], border_rgb[1], border_rgb[2], 120)

    inner_rgb = _mix_rgb(base_rgb, (255, 255, 255), 0.14)
    inner_rgba = (inner_rgb[0], inner_rgb[1], inner_rgb[2], 38)

    x0, y0, x1, y1 = box
    draw.rounded_rectangle((x0+2, y0+2, x1-2, y1-2), radius=max(0, CARD_RADIUS-2), outline=inner_rgba, width=1, fill=None)
    draw.rounded_rectangle(box, radius=CARD_RADIUS, outline=border_rgba, width=CARD_BORDER_W, fill=None)

    inset = 10
    bar = (x0 + inset, y0 + inset, x0 + inset + ACCENT_W, y1 - inset)
    draw.rounded_rectangle(bar, radius=ACCENT_W // 2, fill=(accent[0], accent[1], accent[2], 210), outline=None, width=0)

    hi_rgb = _mix_rgb(base_rgb, (accent[0], accent[1], accent[2]), 0.18)
    hi_rgba = (hi_rgb[0], hi_rgb[1], hi_rgb[2], 55)
    draw.rounded_rectangle((x0+1, y0+1, x1-1, y1-1), radius=max(0, CARD_RADIUS-1), outline=hi_rgba, width=1, fill=None)


def resolve_base_image() -> Path:
    p1 = Path(BASE_IMG_PRIMARY)
    if p1.exists():
        return p1
    return Path(BASE_IMG_FALLBACK)


def render(date_str: str) -> str:
    x0, y0, x1, y1 = SAFE
    safe_w = x1 - x0

    issues_path = Path(REPORT_DIR) / ISSUES_JSON_NAME.format(date=date_str)
    if not issues_path.exists():
        raise FileNotFoundError(f"[FATAL] ISSUES_JSON not found: {issues_path}")

    base_path = resolve_base_image()
    if not base_path.exists():
        raise FileNotFoundError(f"[FATAL] BASE_IMG not found: {base_path}")

    out_dir = Path(OUT_DIR)
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / OUT_NAME.format(date=date_str)

    log(f"BASE_IMG    : {base_path}")
    log(f"ISSUES_JSON : {issues_path}")

    payload = load_json(issues_path)
    cards = payload.get("cards", [])
    if not isinstance(cards, list):
        cards = []
    cards = cards[:MAX_CARDS_RENDER]

    img = Image.open(base_path).convert("RGBA")
    _bg = Image.new("RGBA", img.size, (0, 0, 0, 255))
    img = Image.alpha_composite(_bg, img)

    # ✅ 우측 상단 날짜 먼저
    draw_header_date(img, date_str)

    draw = ImageDraw.Draw(img)

    content_w = safe_w - (SIDE_INSET * 2)
    cx0 = x0 + SIDE_INSET
    cx1 = cx0 + content_w

    gap_between = GAP_BETWEEN_CARDS_4 if len(cards) >= 4 else GAP_BETWEEN_CARDS_3

    # ✅ S02/S04처럼: 타이틀은 SAFE 상단 기준 고정 배치
    avail_top = y0 + TOP_PAD
    avail_bottom = y1 - BOTTOM_RESERVE

    y = avail_top

    # Title banner (S02/S04 동일 배너)
    if RENDER_TITLE:
        title_box = (cx0, y, cx1, y + TITLE_H)
        draw_title_block(img, draw, title_box)
        y = title_box[3] + TITLE_GAP_AFTER

    # Cards
    for i, c in enumerate(cards):
        if y + CARD_H > avail_bottom:
            break

        accent = ACCENTS[i % len(ACCENTS)]
        box = (cx0, y, cx1, y + CARD_H)
        draw_card(draw, box, accent)

        tx0, ty0, tx1, ty1 = box
        ix0 = tx0 + CARD_PAD_X + ACCENT_W + 10
        ix1 = tx1 - CARD_PAD_X
        iw = ix1 - ix0
        iy = ty0 + CARD_PAD_Y

        title = str(c.get("title", "") or "").strip()
        detail = str(c.get("detail", "") or "").strip()

        if title:
            f_t = fit_font_single_line(draw, title, iw, FONT_TITLE, FONT_MIN, bold=True)
            bold_used = Path(FONT_BOLD_CANDIDATES[0]).exists()
            draw_text_strong(draw, (ix0, iy), title, f_t, COL_TEXT_MAIN, bold_used)
            _, th = measure_text(draw, title, f_t)
            iy += th + TITLE_TO_DETAIL_GAP
        else:
            iy += 10

        if detail:
            size = FONT_DETAIL
            lines: List[str] = []
            while size >= FONT_MIN:
                f_d = get_font(size, bold=False)
                lines = wrap_text_to_width(draw, detail, f_d, iw, max_lines=2)
                line_h = max(1, f_d.size + DETAIL_LINE_GAP)
                if lines and (iy + line_h * len(lines) <= (ty1 - CARD_PAD_Y)):
                    break
                size -= 2

            if size < FONT_MIN:
                f_d = get_font(FONT_MIN, bold=False)
                lines = wrap_text_to_width(draw, detail, f_d, iw, max_lines=2)

            line_h = max(1, f_d.size + DETAIL_LINE_GAP)
            for ln in lines[:2]:
                draw.text((ix0, iy), ln, font=f_d, fill=COL_TEXT_SUB)
                iy += line_h

        y = box[3] + gap_between

    img.convert("RGB").save(out_path, "PNG")
    log(f"DONE -> {out_path}")
    return str(out_path)


def main() -> None:
    date_str = sys.argv[1].strip() if len(sys.argv) >= 2 else (FORCE_DATE or "")
    if not date_str:
        picked = pick_latest_date_by_issues_json(REPORT_DIR)
        if not picked:
            raise RuntimeError("[FATAL] FORCE_DATE is empty and no *_2_issues_s03.json found.")
        date_str = picked

    render(date_str)


if __name__ == "__main__":
    main()
