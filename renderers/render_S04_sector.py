# render_S04_sector.py
from __future__ import annotations

import re, json, sys
from io import BytesIO
from pathlib import Path
from datetime import datetime
from typing import Dict, Any, List, Tuple, Optional

import numpy as np
import matplotlib as mpl
import matplotlib.pyplot as plt
from PIL import Image, ImageDraw, ImageFont, ImageFilter

from sector_filter import is_industry_sector  # 기존 프로젝트 필터


# ============================================================
# Project root resolver (config.py 자동 탐색)
# ============================================================

def _find_project_root(start: Path) -> Path:
    start = start.resolve()
    for p in [start, *start.parents]:
        if (p / "config.py").exists():
            return p
    raise RuntimeError(f"[FATAL] config.py not found from: {start}")


PROJECT_DIR = _find_project_root(Path(__file__).parent)
if str(PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIR))

from config import BASE_DIR, SNAPSHOT_DIR  # noqa: E402


def _pick_first_existing(paths: List[Path]) -> Optional[Path]:
    for p in paths:
        if p.exists():
            return p
    return None


# ======================================================================
# [USER CONFIG] ✅ 설정은 여기만
# ======================================================================

FORCE_DATE: Optional[str] = "2025-12-19"

W, H = 1080, 1920
SAFE = (90, 300, 990, 1670)

YOUTUBE_DIR = BASE_DIR / "YouTube"

# ✅ 배경 이미지: PRIMARY 우선, 없으면 fallback
BASE_IMG_PRIMARY_NAME = "S02_body_BASE_1080X1920.png"
BASE_IMG_FALLBACK_NAME = "S02_body_BASE_1080X1920.png"  # 필요 시 다른 파일로 교체

# 출력
OUT_DIR = YOUTUBE_DIR
OUT_NAME = "{date}_S04_sector-{market}.png"

MARKETS_TO_RENDER = ["KOSPI", "KOSDAQ"]

# --------------------------
# 0) 헤더 우측 날짜 (S02와 동일 컨셉)
# --------------------------
HEADER_DATE_ENABLED = True
HEADER_DATE_FORMAT = "YY.MM.DD"     # "YYYY.MM.DD" 도 가능
HEADER_DATE_FS = 50
HEADER_DATE_X_RIGHT = SAFE[2]       # ✅ SAFE 우측 기준 정렬
HEADER_DATE_RIGHT_MARGIN = 0
HEADER_DATE_Y = 135
HEADER_DATE_FILL = (238, 238, 242, 235)
HEADER_DATE_SHADOW = (0, 0, 0, 120)
HEADER_DATE_SHADOW_DXY = (2, 2)

# --------------------------
# 1) 상단 제목 박스
# --------------------------
TITLE_BOX_ENABLED = True
TITLE_TEXT_TEMPLATE = "업종별 수급 동향 - {market}"

SIDE_INSET = 0
TOP_PAD = 14

TITLE_BOX_H = 150
CARD_RADIUS = 30
CARD_BORDER_W = 2
CARD_PAD_X = 26

FONT_HEADER = 60
FONT_MIN = 20

COL_TEXT_MAIN = (238, 238, 242, 255)
COL_TEXT_SUB  = (210, 215, 225, 255)
COL_BORDER    = (170, 180, 200, 120)
STROKE_W_FALLBACK = 2

# ✅ 타이틀 박스를 S02 스타일 배너로 (outline 대신)
TITLE_USE_BANNER = True

# --------------------------
# 2) 제목 아래 요약 텍스트(원본 유지: 박스 없음)
# --------------------------
SUMMARY_TEXT_ENABLED = True
SUMMARY_TOP_N = 2

GAP_AFTER_TITLE_BOX = 30
SUMMARY_BLOCK_H = 170
GAP_AFTER_SUMMARY_TEXT = 120

SUMMARY_PAD_X = 20
SUMMARY_PAD_Y = 10
FONT_SUMMARY_HEAD = 42
FONT_SUMMARY_BODY = 38
SUMMARY_LINE_GAP = 10
SUMMARY_SECTION_GAP = 18

# --------------------------
# 3) 그래프 박스 자동 배치 (원본 유지)
# --------------------------
AUTO_CHART_BOX = False
CHART_SIDE_INSET = 0
CHART_BOTTOM_RESERVE = 140

CHART_BOX_MANUAL = (100, 820, 1020, 1700)  # AUTO_CHART_BOX=False일 때만

# --------------------------
# 4) 차트 내부 레이아웃 (원본 유지)
# --------------------------
LEFT_PAD_PX   = 260
RIGHT_PAD_PX  = 40
TOP_PAD_PX    = 90
BOTTOM_PAD_PX = 140
PANEL_GAP_PX  = 100

HIDE_TOP_XTICKS = True
SHOW_BOTTOM_XLABEL = True

# --------------------------
# 5) 수치 수동 입력(옵션)
# --------------------------
USE_MANUAL_DATA = False

MANUAL_FOREIGN = [
    ("화학", 467),
    ("음식료/담배", 205),
    ("통신", 82),
    ("IT 서비스", -1119),
    ("운송장비/부품", -2161),
    ("전기/전자", -4943),
]

MANUAL_INST = [
    ("금융", 539),
    ("음식료/담배", 516),
    ("오락/문화", 402),
    ("금속", -539),
    ("운송장비/부품", -617),
    ("전기/전자", -3985),
]

# --------------------------
# 6) 차트 스타일 (원본 유지)
# --------------------------
TEXT_MAIN = "#FFFFFF"
TEXT_SUB  = "#FFFFFF"
AXIS_LINE = "#FFFFFF"
GRID_LINE = "#FFFFFF"

POS_C0, POS_C1 = "#B9FFD6", "#00E5FF"
NEG_C0, NEG_C1 = "#FFE08A", "#FF4D8D"

XLIM_PAD_RATIO = 0.14
VALUE_TEXT_OFFSET_RATIO = 0.02

CHART_DPI = 150

LABEL_FONTSIZE   = 18
PANEL_TITLE_SIZE = 18
VALUE_FONTSIZE   = 14
BAR_HEIGHT       = 0.68


# ======================================================================
# Fonts
# ======================================================================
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

mpl.rcParams["font.family"] = "Malgun Gothic"
mpl.rcParams["axes.unicode_minus"] = False


# ======================================================================
# Utils
# ======================================================================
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


def try_load_font(path_candidates: List[str], size: int) -> ImageFont.FreeTypeFont:
    for fp in path_candidates:
        p = Path(fp)
        if p.exists():
            return ImageFont.truetype(str(p), size=size)
    return ImageFont.load_default()


def get_fonts(size: int, bold: bool) -> ImageFont.FreeTypeFont:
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
        f = get_fonts(s, bold=bold)
        w, _ = measure_text(draw, text, f)
        if w <= max_w:
            return f
        s -= 2
    return get_fonts(min_size, bold=bold)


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


def _alpha_composite_with_mask(dst: Image.Image, src: Image.Image, xy: Tuple[int, int], mask_l: Image.Image) -> None:
    tmp = Image.new("RGBA", src.size, (0, 0, 0, 0))
    tmp.paste(src, (0, 0), mask_l)
    dst.alpha_composite(tmp, xy)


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


# ======================================================================
# Header date (S02 동일 컨셉)
# ======================================================================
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
    f = get_fonts(int(HEADER_DATE_FS), bold=True)

    x_right = int(HEADER_DATE_X_RIGHT - HEADER_DATE_RIGHT_MARGIN)
    y = int(HEADER_DATE_Y)

    tw = draw.textlength(text, font=f)
    x = int(x_right - tw)

    dx, dy = HEADER_DATE_SHADOW_DXY
    draw.text((x + dx, y + dy), text, font=f, fill=HEADER_DATE_SHADOW)
    draw.text((x, y), text, font=f, fill=HEADER_DATE_FILL)


# ======================================================================
# Title banner (S02 스타일)  ✅ 타이틀 박스만 일관되게
# ======================================================================
def draw_title_banner(img: Image.Image, box: Tuple[int, int, int, int]) -> None:
    x0, y0, x1, y1 = box
    w = max(1, x1 - x0)
    h = max(1, y1 - y0)

    banner = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    px = banner.load()
    left = (16, 45, 95, 150)
    right = (35, 95, 200, 165)
    for x in range(w):
        t = 0 if w <= 1 else x / (w - 1)
        r = int(left[0] * (1 - t) + right[0] * t)
        g = int(left[1] * (1 - t) + right[1] * t)
        b = int(left[2] * (1 - t) + right[2] * t)
        a = int(left[3] * (1 - t) + right[3] * t)
        for y in range(h):
            px[x, y] = (r, g, b, a)

    hi_h = max(1, int(h * 0.55))
    hi = _vertical_gradient((w, hi_h), (255, 255, 255, 45), (255, 255, 255, 0))
    banner.alpha_composite(hi, (0, 0))

    mask = _rounded_mask((w, h), CARD_RADIUS)

    shadow = Image.new("RGBA", (w, h), (0, 0, 0, 180))
    shadow_mask = mask.filter(ImageFilter.GaussianBlur(radius=10))
    _alpha_composite_with_mask(img, shadow, (x0 + 0, y0 + 12), shadow_mask)

    _alpha_composite_with_mask(img, banner, (x0, y0), mask)

    d = ImageDraw.Draw(img)
    inset = 2
    d.rounded_rectangle(
        (x0 + inset, y0 + inset, x1 - inset, y1 - inset),
        radius=max(1, CARD_RADIUS - inset),
        outline=(255, 255, 255, 40),
        width=1,
    )
    d.rounded_rectangle(
        (x0, y0, x1, y1),
        radius=CARD_RADIUS,
        outline=(210, 225, 245, 90),
        width=2,
    )


# ======================================================================
# Base image resolve (primary -> fallback)
# ======================================================================
def _resolve_base_img() -> Path:
    candidates = [
        YOUTUBE_DIR / BASE_IMG_PRIMARY_NAME,
        YOUTUBE_DIR / BASE_IMG_PRIMARY_NAME.replace("x", "X"),
        YOUTUBE_DIR / BASE_IMG_PRIMARY_NAME.replace("X", "x"),
        YOUTUBE_DIR / BASE_IMG_FALLBACK_NAME,
        YOUTUBE_DIR / BASE_IMG_FALLBACK_NAME.replace("x", "X"),
        YOUTUBE_DIR / BASE_IMG_FALLBACK_NAME.replace("X", "x"),
    ]
    p = _pick_first_existing(candidates)
    if not p:
        raise FileNotFoundError(f"[FATAL] BASE_IMG not found. tried: {[str(x) for x in candidates]}")
    return p


# ======================================================================
# Data helpers (원본 유지)
# ======================================================================
def _parse_signed_int(s: str | None) -> int:
    if s is None:
        return 0
    s = str(s).strip()
    if not s:
        return 0
    sign = -1 if s.startswith("-") else 1
    digits = "".join(ch for ch in s if ch.isdigit())
    if not digits:
        return 0
    return sign * int(digits)


def _collect_sector_pairs(snapshot: Dict[str, Any], market: str, investor_key: str) -> List[Tuple[str, int]]:
    si = snapshot.get("sector_investor") or {}
    markets = si.get("markets") or {}
    rows = markets.get(market, []) or []

    out: List[Tuple[str, int]] = []
    for row in rows:
        name = (row.get("inds_nm_std") or row.get("inds_nm") or "").strip()
        if not name:
            continue
        if not is_industry_sector(name):
            continue
        val = _parse_signed_int(row.get(investor_key, "0"))
        out.append((name, val))
    return out


def _topn_buy_sell(pairs: List[Tuple[str, int]], n: int) -> Tuple[List[Tuple[str, int]], List[Tuple[str, int]]]:
    buys = [(k, v) for k, v in pairs if v > 0]
    sells = [(k, v) for k, v in pairs if v < 0]
    buys = sorted(buys, key=lambda x: x[1], reverse=True)[:n]
    sells = sorted(sells, key=lambda x: x[1])[:n]
    return buys, sells


def _format_names(pairs: List[Tuple[str, int]]) -> str:
    if not pairs:
        return "-"
    return ", ".join([k for k, _ in pairs])


def _build_summary_lines(snapshot: Dict[str, Any], market: str) -> List[str]:
    if USE_MANUAL_DATA:
        f_pairs = [(n, int(v)) for n, v in MANUAL_FOREIGN]
        i_pairs = [(n, int(v)) for n, v in MANUAL_INST]
    else:
        f_pairs = _collect_sector_pairs(snapshot, market, "frgnr_netprps")
        i_pairs = _collect_sector_pairs(snapshot, market, "orgn_netprps")

    f_buy, f_sell = _topn_buy_sell(f_pairs, SUMMARY_TOP_N)
    i_buy, i_sell = _topn_buy_sell(i_pairs, SUMMARY_TOP_N)

    return [
        "■ 외국인 ",
        f"순매수 : {_format_names(f_buy)}",
        f"순매도 : {_format_names(f_sell)}",
        "■ 기관 ",
        f"순매수 : {_format_names(i_buy)}",
        f"순매도 : {_format_names(i_sell)}",
    ]


# ======================================================================
# Title box + Summary text (원본 구조 유지)
# ======================================================================
def _draw_title_box(img: Image.Image, market: str) -> Tuple[int, int, int, int]:
    x0, y0, x1, _ = SAFE
    safe_w = x1 - x0
    draw = ImageDraw.Draw(img)

    content_w = safe_w - (SIDE_INSET * 2)
    cx0 = x0 + SIDE_INSET
    cx1 = cx0 + content_w

    y = y0 + TOP_PAD
    box = (cx0, y, cx1, y + TITLE_BOX_H)

    # ✅ S02 스타일 배너로
    if TITLE_USE_BANNER:
        draw_title_banner(img, box)
    else:
        draw.rounded_rectangle(box, radius=CARD_RADIUS, outline=COL_BORDER, width=CARD_BORDER_W, fill=None)

    inner_x0 = box[0] + CARD_PAD_X
    inner_x1 = box[2] - CARD_PAD_X
    inner_w = inner_x1 - inner_x0

    title_text = TITLE_TEXT_TEMPLATE.format(market=market)
    f = fit_font_single_line(draw, title_text, inner_w, FONT_HEADER, FONT_MIN, bold=True)
    bold_used = Path(FONT_BOLD_CANDIDATES[0]).exists()

    tw, th = measure_text(draw, title_text, f)
    tx = int((box[0] + box[2]) / 2 - tw / 2)

    # ✅ 텍스트 Y 중앙 정렬(원본 유지 + bbox 보정)
    bbox = draw.textbbox((0, 0), title_text, font=f)
    bias = (bbox[1] + bbox[3]) / 2
    cy = (box[1] + box[3]) / 2
    ty = int(cy - bias)

    # 약한 그림자
    draw.text((tx + 2, ty + 2), title_text, font=f, fill=(0, 0, 0, 120))
    draw_text_strong(draw, (tx, ty), title_text, f, COL_TEXT_MAIN, bold_used)

    return box


def _draw_summary_text(img: Image.Image, top_y: int, summary_lines: List[str]) -> Tuple[int, int, int, int]:
    x0, _, x1, _ = SAFE
    draw = ImageDraw.Draw(img)

    ix0 = x0 + SIDE_INSET + SUMMARY_PAD_X
    ix1 = x1 - SIDE_INSET - SUMMARY_PAD_X
    iw = ix1 - ix0

    iy = top_y + SUMMARY_PAD_Y

    f_head = get_fonts(FONT_SUMMARY_HEAD, bold=True)
    f_body = get_fonts(FONT_SUMMARY_BODY, bold=False)
    bold_used = Path(FONT_BOLD_CANDIDATES[0]).exists()

    start_y = iy

    for line in summary_lines:
        if (line or "").strip().startswith("■ 기관"):
            iy += SUMMARY_SECTION_GAP

        is_head = line.endswith("-")
        font = f_head if is_head else f_body
        color = COL_TEXT_MAIN if is_head else COL_TEXT_SUB

        max_lines = 1 if is_head else 2
        wrapped = wrap_text_to_width(draw, line, font, iw, max_lines=max_lines) or [""]

        for j, ln in enumerate(wrapped):
            if is_head:
                draw_text_strong(draw, (ix0, iy), ln, font, color, bold_used)
            else:
                draw.text((ix0, iy), ln, font=font, fill=color)

            _, th = measure_text(draw, ln, font)
            iy += th + (SUMMARY_LINE_GAP if (j == len(wrapped) - 1) else 6)

        if is_head:
            iy += 6

    end_y = min(start_y + SUMMARY_BLOCK_H, iy)
    return (ix0, top_y, ix1, end_y)


# ======================================================================
# Chart overlay (원본 유지: 절대 변경 X)
# ======================================================================
def _hex_to_rgb01(h: str) -> np.ndarray:
    h = h.lstrip("#")
    return np.array([int(h[i:i+2], 16) for i in (0, 2, 4)], dtype=float) / 255.0


def _lerp(c0: np.ndarray, c1: np.ndarray, t: float) -> np.ndarray:
    return c0 * (1 - t) + c1 * t


def _build_colors_bright(values: List[int]) -> List[Tuple[float, float, float, float]]:
    pos0 = _hex_to_rgb01(POS_C0)
    pos1 = _hex_to_rgb01(POS_C1)
    neg0 = _hex_to_rgb01(NEG_C0)
    neg1 = _hex_to_rgb01(NEG_C1)

    n = len(values)
    if n <= 1:
        v = values[0] if values else 0
        c = _lerp(pos0, pos1, 0.7) if v >= 0 else _lerp(neg0, neg1, 0.7)
        return [(float(c[0]), float(c[1]), float(c[2]), 1.0)]

    ts = np.linspace(0.25, 0.95, n)
    out: List[Tuple[float, float, float, float]] = []
    for v, t in zip(values, ts):
        c = _lerp(pos0, pos1, float(t)) if v >= 0 else _lerp(neg0, neg1, float(t))
        out.append((float(c[0]), float(c[1]), float(c[2]), 1.0))
    return out


def _style_axes(ax, is_top: bool):
    ax.set_facecolor("none")
    ax.tick_params(colors=TEXT_SUB)

    ax.title.set_color(TEXT_MAIN)
    ax.xaxis.label.set_color(TEXT_SUB)
    ax.yaxis.label.set_color(TEXT_SUB)

    for t in ax.get_xticklabels():
        t.set_color(TEXT_SUB)
    for t in ax.get_yticklabels():
        t.set_color(TEXT_MAIN)

    for sp in ax.spines.values():
        sp.set_color(AXIS_LINE)
        sp.set_alpha(0.25)

    ax.grid(axis="x", color=GRID_LINE, alpha=0.12, linewidth=0.9)

    if is_top and HIDE_TOP_XTICKS:
        ax.tick_params(axis="x", which="both", bottom=False, labelbottom=False)


def _compute_axes_rects(w_px: int, h_px: int) -> Tuple[List[float], List[float]]:
    L = LEFT_PAD_PX / w_px
    R = RIGHT_PAD_PX / w_px
    T = TOP_PAD_PX / h_px
    B = BOTTOM_PAD_PX / h_px
    G = PANEL_GAP_PX / h_px

    usable_h = 1.0 - T - B
    panel_h = (usable_h - G) / 2.0
    if panel_h <= 0:
        raise RuntimeError("[FATAL] TOP/BOTTOM/PANEL_GAP 설정이 너무 큽니다.")

    rect_bottom = [L, B, 1.0 - L - R, panel_h]
    rect_top    = [L, B + panel_h + G, 1.0 - L - R, panel_h]
    return rect_top, rect_bottom


def _get_chart_panel_data(snapshot: Dict[str, Any], market: str) -> Tuple[List[str], List[int], List[str], List[int]]:
    if USE_MANUAL_DATA:
        names_f = [n for n, _ in MANUAL_FOREIGN]
        values_f = [int(v) for _, v in MANUAL_FOREIGN]
        names_i = [n for n, _ in MANUAL_INST]
        values_i = [int(v) for _, v in MANUAL_INST]
        return names_f, values_f, names_i, values_i

    f_pairs = _collect_sector_pairs(snapshot, market, "frgnr_netprps")
    f_buy, f_sell = _topn_buy_sell(f_pairs, 3)
    ordered_f = f_buy + list(reversed(f_sell))
    names_f = [k for k, _ in ordered_f]
    values_f = [v for _, v in ordered_f]

    i_pairs = _collect_sector_pairs(snapshot, market, "orgn_netprps")
    i_buy, i_sell = _topn_buy_sell(i_pairs, 3)
    ordered_i = i_buy + list(reversed(i_sell))
    names_i = [k for k, _ in ordered_i]
    values_i = [v for _, v in ordered_i]

    return names_f, values_f, names_i, values_i


def _make_overlay_chart(snapshot: Dict[str, Any], market: str, w_px: int, h_px: int) -> Image.Image:
    names_f, values_f, names_i, values_i = _get_chart_panel_data(snapshot, market)
    max_abs = max(max(abs(v) for v in values_f), max(abs(v) for v in values_i)) or 1
    xlim = max_abs * (1.0 + XLIM_PAD_RATIO)
    offset = xlim * VALUE_TEXT_OFFSET_RATIO

    abs_all: List[Tuple[int, str, int]] = []
    abs_all.extend((abs(v), "f", idx) for idx, v in enumerate(values_f))
    abs_all.extend((abs(v), "i", idx) for idx, v in enumerate(values_i))
    _, global_panel, global_index = max(abs_all, key=lambda x: x[0])

    fig = plt.figure(figsize=(w_px / CHART_DPI, h_px / CHART_DPI), dpi=CHART_DPI)
    fig.patch.set_alpha(0.0)

    rect_top, rect_bottom = _compute_axes_rects(w_px, h_px)
    ax_f = fig.add_axes(rect_top)
    ax_i = fig.add_axes(rect_bottom)

    _style_axes(ax_f, is_top=True)
    _style_axes(ax_i, is_top=False)

    colors_f = _build_colors_bright(values_f)
    colors_i = _build_colors_bright(values_i)

    y_f = np.arange(len(names_f))
    ax_f.barh(y_f, values_f, color=colors_f, height=BAR_HEIGHT)
    ax_f.set_yticks(y_f)
    ax_f.set_yticklabels(names_f, fontsize=LABEL_FONTSIZE, color=TEXT_MAIN)
    ax_f.invert_yaxis()
    ax_f.axvline(0, color=AXIS_LINE, linewidth=1.05, alpha=0.65)
    ax_f.set_xlim(-xlim, xlim)
    ax_f.set_title(f"{market} - 외국인               ", fontsize=PANEL_TITLE_SIZE, pad=8, color=TEXT_MAIN)

    for idx, (y, v) in enumerate(zip(y_f, values_f)):
        txt = f"{v:,}"
        inside = (global_panel == "f" and global_index == idx)
        if inside:
            x = v - offset if v >= 0 else v + offset
            ha = "right" if v >= 0 else "left"
            ax_f.text(x, y, txt, va="center", ha=ha, fontsize=VALUE_FONTSIZE, color="#FFFFFF", fontweight="bold")
        else:
            if v >= 0:
                ax_f.text(v, y, " " + txt, va="center", ha="left", fontsize=VALUE_FONTSIZE, color=TEXT_MAIN)
            else:
                ax_f.text(v, y, txt + " ", va="center", ha="right", fontsize=VALUE_FONTSIZE, color=TEXT_MAIN)

    y_i = np.arange(len(names_i))
    ax_i.barh(y_i, values_i, color=colors_i, height=BAR_HEIGHT)
    ax_i.set_yticks(y_i)
    ax_i.set_yticklabels(names_i, fontsize=LABEL_FONTSIZE, color=TEXT_MAIN)
    ax_i.invert_yaxis()
    ax_i.axvline(0, color=AXIS_LINE, linewidth=1.05, alpha=0.65)
    ax_i.set_xlim(-xlim, xlim)
    ax_i.set_title(f"{market} - 기관               ", fontsize=PANEL_TITLE_SIZE, pad=8, color=TEXT_MAIN)

    if SHOW_BOTTOM_XLABEL:
        ax_i.set_xlabel("순매수(+)\n순매도(-) 금액(억)", fontsize=13, color=TEXT_SUB)

    for idx, (y, v) in enumerate(zip(y_i, values_i)):
        txt = f"{v:,}"
        inside = (global_panel == "i" and global_index == idx)
        if inside:
            x = v - offset if v >= 0 else v + offset
            ha = "right" if v >= 0 else "left"
            ax_i.text(x, y, txt, va="center", ha=ha, fontsize=VALUE_FONTSIZE, color="#FFFFFF", fontweight="bold")
        else:
            if v >= 0:
                ax_i.text(v, y, " " + txt, va="center", ha="left", fontsize=VALUE_FONTSIZE, color=TEXT_MAIN)
            else:
                ax_i.text(v, y, txt + " ", va="center", ha="right", fontsize=VALUE_FONTSIZE, color=TEXT_MAIN)

    buf = BytesIO()
    fig.savefig(buf, format="png", dpi=CHART_DPI, transparent=True)
    plt.close(fig)
    buf.seek(0)
    return Image.open(buf).convert("RGBA")


# ======================================================================
# Layout (원본 유지)
# ======================================================================
def _resolve_chart_box(title_box: Optional[Tuple[int,int,int,int]], summary_rect: Optional[Tuple[int,int,int,int]]) -> Tuple[int,int,int,int]:
    if not AUTO_CHART_BOX:
        return CHART_BOX_MANUAL

    sx0, sy0, sx1, sy1 = SAFE
    x0 = sx0 + CHART_SIDE_INSET
    x1 = sx1 - CHART_SIDE_INSET

    if SUMMARY_TEXT_ENABLED and summary_rect:
        y0 = summary_rect[3] + GAP_AFTER_SUMMARY_TEXT
    elif title_box:
        y0 = title_box[3] + GAP_AFTER_TITLE_BOX
    else:
        y0 = sy0 + 14

    y1 = sy1 - CHART_BOTTOM_RESERVE
    y0 = min(int(y0), int(y1) - 10)
    return (int(x0), int(y0), int(x1), int(y1))


# ======================================================================
# Main
# ======================================================================
def render_one(date_str: str, market: str) -> str:
    base_path = _resolve_base_img()

    snapshot_path = SNAPSHOT_DIR / f"{date_str}.json"
    if not snapshot_path.exists():
        raise FileNotFoundError(f"[FATAL] snapshot json not found: {snapshot_path}")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_path = OUT_DIR / OUT_NAME.format(date=date_str, market=market)

    snapshot = load_json(snapshot_path)

    bg = Image.open(base_path).convert("RGBA")
    if bg.size != (W, H):
        bg = bg.resize((W, H), Image.LANCZOS)

    # ✅ 헤더 우측 날짜
    draw_header_date(bg, date_str)

    title_box = None
    if TITLE_BOX_ENABLED:
        title_box = _draw_title_box(bg, market)

    summary_rect = None
    if SUMMARY_TEXT_ENABLED:
        top_y = (title_box[3] + GAP_AFTER_TITLE_BOX) if title_box else (SAFE[1] + TOP_PAD)
        lines = _build_summary_lines(snapshot, market)
        summary_rect = _draw_summary_text(bg, top_y, lines)

    # ✅ 차트 박스/크기/렌더링 = 원본 그대로
    chart_box = _resolve_chart_box(title_box, summary_rect)
    x0, y0, x1, y1 = chart_box
    w_px = max(1, x1 - x0)
    h_px = max(1, y1 - y0)

    chart_img = _make_overlay_chart(snapshot, market=market, w_px=w_px, h_px=h_px)

    overlay_full = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    overlay_full.paste(chart_img, (x0, y0), chart_img)
    out = Image.alpha_composite(bg, overlay_full)

    # ✅ RGB로 저장(투명/흰배경/틈 이슈 방지)
    out.convert("RGB").save(out_path, "PNG")
    log(f"DONE -> {out_path}")
    log(f"MARKET={market} / CHART_BOX = {chart_box}")
    return str(out_path)


def main() -> None:
    date_str = sys.argv[1].strip() if len(sys.argv) >= 2 else (FORCE_DATE or "")
    if not date_str:
        raise RuntimeError("[FATAL] FORCE_DATE is empty.")

    for m in MARKETS_TO_RENDER:
        render_one(date_str, m)


if __name__ == "__main__":
    main()
