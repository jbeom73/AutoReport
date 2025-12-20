# render_S01_title.py
# TEXT + ✅ S03 타이틀 배너 박스 스타일(panel_rect에 적용)
# - 배경 PNG는 그대로 유지 (색보정/블러/노이즈 추가 없음)
# - 위치 anchor 계산(frame_rect/panel_rect/inner/title_area/date_area)은 그대로 사용
# - ✅ panel_rect 영역에 S03 스타일(그라데이션/하이라이트/블러 섀도우/라인)로 "채움"

from __future__ import annotations

import sys
import unicodedata
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFont, ImageFilter

# ============================================================
# ✅ Bootstrap
# ============================================================
PROJECT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_DIR))
from config import BASE_DIR  # noqa: E402

# ============================================================
# [USER CONFIG] ✅ 여기만 수정
# ============================================================
FORCE_DATE = "2025-12-19"

YOUTUBE_DIR = BASE_DIR / "YouTube"
BASE_IMG = YOUTUBE_DIR / "S01_TITLE_BASE_1080x1920_NEW.png"

OUT_DIR = YOUTUBE_DIR
OUT_NAME = "{date}_S01_title.png"

TITLE_TEXT = "오늘의 증시\n마감 요약"
DATE_TEMPLATE = "{date}"  # "{date_dot}" 가능

SAFE = (90, 300, 990, 1670)

# ============================================================
# ✅ Layout anchors (기존 위치 유지용)
# ============================================================
FRAME_W_RATIO = 1
FRAME_H = 650
FRAME_SHIFT_Y = -250

PANEL_INSET = 22

# inner padding (기존 그대로)
PAD_X = 52
PAD_TOP = 46
PAD_BOTTOM = 40

# title/date split (기존 그대로)
DATE_AREA_H = 150
GAP_TITLE_TO_DATE = 56

# ============================================================
# ✅ S03 타이틀 배너 박스 스타일(panel_rect에 적용)
# ============================================================
PANEL_RADIUS = 42  # 라운드(원하면 조절)

# 그라데이션 컬러(좌->우) : S03 그대로
BANNER_LEFT  = (16, 45, 95, 150)
BANNER_RIGHT = (35, 95, 200, 165)

# 상단 하이라이트(세로 그라데이션) : S03 그대로
HILITE_TOP = (255, 255, 255, 45)
HILITE_BOT = (255, 255, 255, 0)
HILITE_H_RATIO = 0.55

# 섀도우(블러) : S03 그대로 감각
SHADOW_RGBA = (0, 0, 0, 180)
SHADOW_BLUR = 10
SHADOW_DX = 0
SHADOW_DY = 12

# 외곽 라인(2중) : S03 그대로
OUTLINE_INNER = (255, 255, 255, 40)     # 얇은 라인
OUTLINE_OUTER = (210, 225, 245, 90)     # 외곽 라인
OUTLINE_OUTER_W = 2

# ─────────────────────────────────────────────
# (네가 덮어쓴 다른 팔레트가 있으면 아래가 최종 적용됨)
BANNER_LEFT  = (10, 55, 70, 155)
BANNER_RIGHT = (40, 210, 220, 175)
HILITE_TOP   = (255, 255, 255, 26)
OUTLINE_INNER = (255, 255, 255, 16)
OUTLINE_OUTER = (200, 245, 245, 70)
# ─────────────────────────────────────────────

# ============================================================
# Typography
# ============================================================
FS_TITLE_START = 140
FS_TITLE_MIN = 130
TITLE_LINE_GAP = 30

FS_DATE_START = 88
FS_DATE_MIN = 62

COL_TITLE = (255, 255, 255, 255)
COL_DATE  = (240, 245, 252, 255)

TITLE_SHADOW = (0, 0, 0, 160)
DATE_SHADOW  = (0, 0, 0, 95)
TITLE_SHADOW_DXY = (2, 3)
DATE_SHADOW_DXY  = (1, 2)

# ✅ 제목만 더 굵게: stroke로 두께 추가  # ✅ [BOLD-UP]
TITLE_STROKE_W = 2  # 2~3 추천. 더 두꺼우면 3.

# Fonts
FONT_REG_PATHS: List[str] = [
    r"C:\Windows\Fonts\malgun.ttf",
    r"C:\Windows\Fonts\malgunsl.ttf",
    r"C:\Windows\Fonts\arial.ttf",
]
FONT_BOLD_PATHS: List[str] = [
    r"C:\Windows\Fonts\malgunbd.ttf",
    r"C:\Windows\Fonts\malgun.ttf",
    r"C:\Windows\Fonts\arialbd.ttf",
    r"C:\Windows\Fonts\arial.ttf",
]

# ============================================================
# Utils
# ============================================================
def _first_existing(paths: List[str]) -> Optional[str]:
    for fp in paths:
        if Path(fp).exists():
            return fp
    return None


def load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    if bold:
        fp = _first_existing(FONT_BOLD_PATHS)
        if fp:
            return ImageFont.truetype(fp, size=size)
    fp = _first_existing(FONT_REG_PATHS)
    if fp:
        return ImageFont.truetype(fp, size=size)
    return ImageFont.load_default()


def measure_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont) -> Tuple[int, int]:
    bbox = draw.textbbox((0, 0), text, font=font, stroke_width=0)
    return int(bbox[2] - bbox[0]), int(bbox[3] - bbox[1])


def date_to_dot(date_str: str) -> str:
    try:
        dt_ = datetime.strptime(date_str.strip(), "%Y-%m-%d")
        return dt_.strftime("%Y.%m.%d")
    except Exception:
        return (date_str or "").replace("-", ".")


def sanitize_text(s: str) -> str:
    s = (s or "").replace("\u0332", "").replace("\u0331", "")
    return "".join(ch for ch in s if unicodedata.category(ch) != "Mn")


def split_two_lines(title: str) -> List[str]:
    t = (title or "").strip()
    if not t:
        return ["", ""]
    if "\n" in t:
        parts = [p.strip() for p in t.split("\n")]
        if len(parts) >= 2:
            return [parts[0], parts[1]]
        return [parts[0], ""]
    if " " in t:
        w = [x for x in t.split(" ") if x]
        if len(w) >= 2:
            return [w[0], " ".join(w[1:])]
    n = len(t)
    cut = max(1, n // 2)
    return [t[:cut], t[cut:]]


def fit_font_two_lines(
    draw: ImageDraw.ImageDraw,
    lines: List[str],
    max_w: int,
    max_h: int,
    start_size: int,
    min_size: int,
    bold: bool = True,
    line_gap: int = 10,
) -> ImageFont.FreeTypeFont:
    s = start_size
    while s >= min_size:
        f = load_font(s, bold=bold)
        ws = [measure_text(draw, ln, f)[0] for ln in lines]
        hs = [measure_text(draw, ln, f)[1] for ln in lines]
        total_h = sum(hs) + line_gap * (len(lines) - 1)
        if max(ws) <= max_w and total_h <= max_h:
            return f
        s -= 2
    return load_font(min_size, bold=bold)


def fit_font_single_line(
    draw: ImageDraw.ImageDraw,
    text: str,
    max_w: int,
    start_size: int,
    min_size: int,
    bold: bool = True,
) -> ImageFont.FreeTypeFont:
    s = start_size
    while s >= min_size:
        f = load_font(s, bold=bold)
        w, _ = measure_text(draw, text, f)
        if w <= max_w:
            return f
        s -= 2
    return load_font(min_size, bold=bold)


def draw_centered_two_lines(
    draw: ImageDraw.ImageDraw,
    box: Tuple[int, int, int, int],
    lines: List[str],
    font: ImageFont.ImageFont,
    fill: Tuple[int, int, int, int],
    shadow_fill: Tuple[int, int, int, int],
    shadow_dxy: Tuple[int, int],
    line_gap: int,
) -> None:
    x0, y0, x1, y1 = box
    cx = (x0 + x1) / 2
    cy = (y0 + y1) / 2

    sizes = [measure_text(draw, ln, font) for ln in lines]
    total_h = sum(h for _, h in sizes) + line_gap * (len(lines) - 1)
    y = cy - total_h / 2

    for ln, (w, h) in zip(lines, sizes):
        x = cx - w / 2
        dx, dy = shadow_dxy
        draw.text((x + dx, y + dy), ln, font=font, fill=shadow_fill)
        # ✅ 제목만 더 굵게(stroke)  # ✅ [BOLD-UP]
        draw.text(
            (x, y),
            ln,
            font=font,
            fill=fill,
            stroke_width=TITLE_STROKE_W,
            stroke_fill=fill,
        )
        y += h + line_gap


def draw_centered_single(
    draw: ImageDraw.ImageDraw,
    box: Tuple[int, int, int, int],
    text: str,
    font: ImageFont.ImageFont,
    fill: Tuple[int, int, int, int],
    shadow_fill: Tuple[int, int, int, int],
    shadow_dxy: Tuple[int, int],
) -> None:
    x0, y0, x1, y1 = box
    tw, th = measure_text(draw, text, font)
    x = int((x0 + x1) / 2 - tw / 2)
    y = int((y0 + y1) / 2 - th / 2)
    dx, dy = shadow_dxy
    draw.text((x + dx, y + dy), text, font=font, fill=shadow_fill)
    draw.text((x, y), text, font=font, fill=fill)


# ============================================================
# ✅ S03 배너 유틸/렌더 그대로 이식
# ============================================================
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


def draw_s03_style_banner(base_img: Image.Image, box: Tuple[int, int, int, int]) -> None:
    """
    S03 draw_title_banner와 동일한 시각 스타일을
    S01 panel_rect 영역에 적용.
    """
    x0, y0, x1, y1 = box
    bw = max(1, x1 - x0)
    bh = max(1, y1 - y0)

    # 좌->우 그라데이션
    banner = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    px = banner.load()
    left = BANNER_LEFT
    right = BANNER_RIGHT
    for x in range(bw):
        t = 0 if bw <= 1 else x / (bw - 1)
        r = int(left[0] * (1 - t) + right[0] * t)
        g = int(left[1] * (1 - t) + right[1] * t)
        b = int(left[2] * (1 - t) + right[2] * t)
        a = int(left[3] * (1 - t) + right[3] * t)
        for y in range(bh):
            px[x, y] = (r, g, b, a)

    # 상단 하이라이트(세로 그라데이션)
    hi_h = max(1, int(bh * HILITE_H_RATIO))
    hi = _vertical_gradient((bw, hi_h), HILITE_TOP, HILITE_BOT)
    banner.alpha_composite(hi, (0, 0))

    # 라운드 마스크
    mask = _rounded_mask((bw, bh), PANEL_RADIUS)

    # 섀도우(블러)
    shadow = Image.new("RGBA", (bw, bh), SHADOW_RGBA)
    shadow_mask = mask.filter(ImageFilter.GaussianBlur(radius=SHADOW_BLUR))
    _alpha_composite_with_mask(base_img, shadow, (x0 + SHADOW_DX, y0 + SHADOW_DY), shadow_mask)

    # 배너 본체
    _alpha_composite_with_mask(base_img, banner, (x0, y0), mask)

    # 2중 라인
    d = ImageDraw.Draw(base_img)
    inset = 2
    d.rounded_rectangle(
        (x0 + inset, y0 + inset, x1 - inset, y1 - inset),
        radius=max(1, PANEL_RADIUS - inset),
        outline=OUTLINE_INNER,
        width=1,
    )
    d.rounded_rectangle(
        (x0, y0, x1, y1),
        radius=PANEL_RADIUS,
        outline=OUTLINE_OUTER,
        width=OUTLINE_OUTER_W,
    )


# ============================================================
# Render
# ============================================================
def render(date_str: str) -> str:
    base_path = Path(BASE_IMG)
    if not base_path.exists():
        raise FileNotFoundError(f"[FATAL] BASE_IMG not found: {base_path}")

    out_dir = Path(OUT_DIR)
    out_dir.mkdir(parents=True, exist_ok=True)

    img = Image.open(base_path).convert("RGBA")
    draw = ImageDraw.Draw(img)

    sx0, sy0, sx1, sy1 = SAFE
    safe_w = sx1 - sx0
    safe_cx = (sx0 + sx1) / 2
    safe_cy = (sy0 + sy1) / 2

    # text
    tl = split_two_lines(TITLE_TEXT)
    title_lines = [sanitize_text(tl[0]), sanitize_text(tl[1])]

    date_dot = date_to_dot(date_str)
    date_line = (DATE_TEMPLATE or "{date}").format(date=date_str, date_dot=date_dot).strip()
    date_line = sanitize_text(date_line)

    # ✅ 기존 프레임/패널 기준 좌표를 "그대로" 사용
    frame_w = int(safe_w * FRAME_W_RATIO)
    frame_h = FRAME_H
    fx0 = int(safe_cx - frame_w / 2)
    fy0 = int((safe_cy + FRAME_SHIFT_Y) - frame_h / 2)
    frame_rect = (fx0, fy0, fx0 + frame_w, fy0 + frame_h)

    px0 = frame_rect[0] + PANEL_INSET
    py0 = frame_rect[1] + PANEL_INSET
    px1 = frame_rect[2] - PANEL_INSET
    py1 = frame_rect[3] - PANEL_INSET
    panel_rect = (px0, py0, px1, py1)

    # ✅ S03 스타일 배너 박스(panel_rect) 그리기
    draw_s03_style_banner(img, panel_rect)

    inner = (
        panel_rect[0] + PAD_X,
        panel_rect[1] + PAD_TOP,
        panel_rect[2] - PAD_X,
        panel_rect[3] - PAD_BOTTOM,
    )

    divider_y = inner[3] - DATE_AREA_H - GAP_TITLE_TO_DATE
    title_area = (inner[0], inner[1], inner[2], divider_y)
    date_area = (inner[0], divider_y + GAP_TITLE_TO_DATE, inner[2], inner[3])

    # fit fonts
    f_title = fit_font_two_lines(
        draw,
        title_lines,
        max_w=(title_area[2] - title_area[0]),
        max_h=(title_area[3] - title_area[1]),
        start_size=FS_TITLE_START,
        min_size=FS_TITLE_MIN,
        bold=True,
        line_gap=TITLE_LINE_GAP,
    )
    f_date = fit_font_single_line(
        draw,
        date_line,
        max_w=(date_area[2] - date_area[0]),
        start_size=FS_DATE_START,
        min_size=FS_DATE_MIN,
        bold=True,
    )

    # draw text
    draw_centered_two_lines(
        draw,
        title_area,
        title_lines,
        font=f_title,
        fill=COL_TITLE,
        shadow_fill=TITLE_SHADOW,
        shadow_dxy=TITLE_SHADOW_DXY,
        line_gap=TITLE_LINE_GAP,
    )
    draw_centered_single(
        draw,
        date_area,
        date_line,
        font=f_date,
        fill=COL_DATE,
        shadow_fill=DATE_SHADOW,
        shadow_dxy=DATE_SHADOW_DXY,
    )

    out_path = out_dir / OUT_NAME.format(date=date_str)
    img.save(out_path, "PNG")
    print(f"DONE -> {out_path}")
    return str(out_path)


def main() -> None:
    date_str = sys.argv[1].strip() if len(sys.argv) >= 2 else FORCE_DATE
    if not date_str:
        raise RuntimeError("date_str is empty.")
    render(date_str)


if __name__ == "__main__":
    main()
