# render_S06_liquidity.py
from __future__ import annotations

import re
import sys
import json
import datetime as dt
from io import BytesIO
from pathlib import Path
from typing import List, Tuple, Optional

import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from PIL import Image, ImageDraw, ImageFont, ImageFilter

import _render_common as rc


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

from config import BASE_DIR, SNAPSHOT_DIR, REPORT_DIR  # noqa: E402


# ============================================================
# [USER CONFIG] ✅ 설정은 여기만
# ============================================================

FORCE_DATE: Optional[str] = "2025-12-19"

W, H = 1080, 1920
SAFE = (90, 300, 990, 1670)

YOUTUBE_DIR = BASE_DIR / "YouTube"
BASE_IMG_NAME = "S02_body_BASE_1080x1920.png"
OUT_DIR = YOUTUBE_DIR
OUT_NAME = "{date}_S06_liquidity.png"

LIQUIDITY_JSON_NAME = "liquidity_daily.json"
TEXT_REPORT_NAME    = "{date}_5_deposit_credit.txt"

SIDE_INSET = 0
TOP_PAD = 14
GAP_AFTER_HEADER = 54

# ------------------------------------------------------------
# ✅ HEADER DATE (우측 상단 날짜: S03/S04 동일)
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
# ✅ TITLE (S03/S04 동일 배너 + 동일 위치/크기)
# ------------------------------------------------------------
HEADER_H = 150
CARD_RADIUS = 30
CARD_BORDER_W = 2
CARD_PAD_X = 26
CARD_PAD_Y = 22

TEXT_BLOCK_TOP_PAD = 6
GAP_DATE_TO_LIST = 26
LIST_LINE_GAP = 12

FONT_HEADER = 60
FONT_TITLE = 42
FONT_DETAIL = 35
FONT_MIN = 20

COL_TEXT_MAIN = (255, 255, 255, 255)
COL_TEXT_SUB  = (255, 255, 255, 255)
COL_BORDER = (255, 255, 255, 255)
STROKE_W_FALLBACK = 2

CHART_X = SAFE[0]
CHART_Y = 750
CHART_W = SAFE[2] - SAFE[0]
CHART_H = 900

DPI = 140
SCALER_TO_TRILLION = 1_000_000_000_000
LAST_N_DAYS: Optional[int] = 250

COLOR_DEP = "#4EA8FF"
COLOR_CR  = "#FF5CF4"
TEXT_COLOR = "white"
GRID_ALPHA = 0.18
SPINE_ALPHA = 0.45
TICK_FS = 15
LABEL_FS = 15
TITLE_FS = 18
LEGEND_FS = 15
SHOW_GRID = True

TITLE_TEXT = "증시 자금 동향"
BULLET = "•"

APPEND_D_MINUS_2 = True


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


def get_report_iso_date() -> str:
    def _scan_dates_from_files(dir_path: Path, pattern: re.Pattern) -> List[str]:
        out: List[str] = []
        if not dir_path.exists():
            return out
        for p in dir_path.glob("*"):
            m = pattern.search(p.name)
            if m:
                out.append(m.group(1))
        return out

    dates: List[str] = []
    dates += _scan_dates_from_files(REPORT_DIR, re.compile(r"(\d{4}-\d{2}-\d{2})_5_deposit_credit\.txt$"))
    if dates:
        return max(dates)

    dates = _scan_dates_from_files(SNAPSHOT_DIR, re.compile(r"(\d{4}-\d{2}-\d{2})\.json$"))
    if dates:
        return max(dates)

    return dt.date.today().isoformat()


def _resolve_base_bg_path() -> Path:
    candidates = [
        YOUTUBE_DIR / BASE_IMG_NAME,
        YOUTUBE_DIR / BASE_IMG_NAME.replace("x", "X"),
        YOUTUBE_DIR / BASE_IMG_NAME.replace("X", "x"),
    ]
    for p in candidates:
        if p.exists():
            return p
    raise FileNotFoundError(f"[FATAL] BASE_IMG not found. tried: {[str(x) for x in candidates]}")


def _load_base_bg() -> Image.Image:
    base_path = _resolve_base_bg_path()
    img = Image.open(base_path).convert("RGBA")
    if img.size != (W, H):
        img = img.resize((W, H), Image.LANCZOS)
    # halo 방지
    _bg = Image.new("RGBA", img.size, (0, 0, 0, 255))
    img = Image.alpha_composite(_bg, img)
    return img


def _safe_save_png(img: Image.Image, out_path: Path) -> None:
    sp = getattr(rc, "save_png", None)
    if sp is not None:
        sp(img, str(out_path))
        return
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, "PNG")


def _draw_footer(draw: ImageDraw.ImageDraw) -> None:
    fn = getattr(rc, "draw_footer", None)
    if fn is not None:
        fn(draw)


def load_deposit_text_lines(date_str: str) -> List[str]:
    p = REPORT_DIR / TEXT_REPORT_NAME.format(date=date_str)
    if not p.exists():
        return []
    text = p.read_text(encoding="utf-8", errors="ignore")
    text = (text or "").replace("\r\n", "\n").strip()
    return [ln.strip() for ln in text.split("\n") if ln.strip()]


def _load_liquidity_rows(json_path: Path) -> List[Tuple[dt.date, int, int]]:
    if not json_path.exists():
        raise FileNotFoundError(f"[FATAL] liquidity json not found: {json_path}")

    payload = json.loads(json_path.read_text(encoding="utf-8"))
    columns = payload["columns"]
    data = payload["data"]

    idx_date = columns.index("date")
    idx_dep = columns.index("deposit")
    idx_cr = columns.index("credit_balance")

    rows: List[Tuple[dt.date, int, int]] = []
    for row in data:
        ds = row[idx_date]
        dep = row[idx_dep]
        cr = row[idx_cr]
        if ds and dep is not None and cr is not None:
            y, m, d = map(int, str(ds).split("-"))
            rows.append((dt.date(y, m, d), int(dep), int(cr)))

    if LAST_N_DAYS is not None and len(rows) > LAST_N_DAYS:
        rows = rows[-LAST_N_DAYS:]
    return rows


def _plot_liquidity_to_rgba(rows: List[Tuple[dt.date, int, int]], width_px: int, height_px: int) -> Image.Image:
    dates = [r[0] for r in rows]
    deposits = [r[1] for r in rows]
    credits = [r[2] for r in rows]

    last_date = dates[-1]
    last_date_str = f"{last_date.year}.{last_date.month:02d}.{last_date.day:02d}"

    dep_trill = [v / SCALER_TO_TRILLION for v in deposits]
    cr_trill = [v / SCALER_TO_TRILLION for v in credits]

    plt.rcParams["font.family"] = "Malgun Gothic"
    plt.rcParams["axes.unicode_minus"] = False

    fig_w_in = width_px / DPI
    fig_h_in = height_px / DPI

    fig, ax_left = plt.subplots(figsize=(fig_w_in, fig_h_in), dpi=DPI)
    ax_right = ax_left.twinx()

    fig.patch.set_alpha(0)
    ax_left.set_facecolor((0, 0, 0, 0))
    ax_right.set_facecolor((0, 0, 0, 0))

    line_dep, = ax_left.plot(dates, dep_trill, linewidth=2.4, color=COLOR_DEP, linestyle="-", label="고객예탁금", zorder=3)
    line_cr, = ax_right.plot(dates, cr_trill, linewidth=2.4, color=COLOR_CR, linestyle="--", label="신용잔고", zorder=3)

    ax_left.set_title(f"고객예탁금 및 신용잔고 ({last_date_str} 기준)", fontsize=TITLE_FS, pad=10, color=TEXT_COLOR)
    ax_left.set_xlabel("날짜", fontsize=LABEL_FS, color=TEXT_COLOR)
    ax_left.set_ylabel("고객예탁금 (조원)", fontsize=LABEL_FS, color=TEXT_COLOR)
    ax_right.set_ylabel("신용잔고 (조원)", fontsize=LABEL_FS, color=TEXT_COLOR)

    ax_left.tick_params(axis="both", colors=TEXT_COLOR, labelsize=TICK_FS)
    ax_right.tick_params(axis="y", colors=TEXT_COLOR, labelsize=TICK_FS)

    spine_rgba = (1, 1, 1, SPINE_ALPHA)
    for sp in ax_left.spines.values():
        sp.set_color(spine_rgba)
    for sp in ax_right.spines.values():
        sp.set_color(spine_rgba)

    locator = mdates.AutoDateLocator(minticks=4, maxticks=6)
    ax_left.xaxis.set_major_locator(locator)
    ax_left.xaxis.set_major_formatter(mdates.ConciseDateFormatter(locator))

    if SHOW_GRID:
        ax_left.grid(True, alpha=GRID_ALPHA, color="white")

    leg = ax_left.legend([line_dep, line_cr], ["고객예탁금", "신용잔고"], loc="lower right", frameon=True, fontsize=LEGEND_FS)
    leg.get_frame().set_alpha(0.18)
    leg.get_frame().set_edgecolor((1, 1, 1, 0.22))
    leg.get_frame().set_facecolor((0, 0, 0, 0.35))
    for t in leg.get_texts():
        t.set_color(TEXT_COLOR)

    fig.subplots_adjust(left=0.10, right=0.90, bottom=0.20, top=0.88)

    buf = BytesIO()
    fig.savefig(buf, format="png", dpi=DPI, transparent=True)
    plt.close(fig)
    buf.seek(0)

    chart = Image.open(buf).convert("RGBA")
    if chart.size != (width_px, height_px):
        chart = chart.resize((width_px, height_px), Image.LANCZOS)
    return chart


# ============================================================
# Header date (S03/S04 동일)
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
# Title banner (S03/S04 동일)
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

    mask = _rounded_mask((bw, bh), CARD_RADIUS)

    shadow = Image.new("RGBA", (bw, bh), (0, 0, 0, 180))
    shadow_mask = mask.filter(ImageFilter.GaussianBlur(radius=10))
    _alpha_composite_with_mask(base_img, shadow, (x0 + 0, y0 + 12), shadow_mask)

    _alpha_composite_with_mask(base_img, banner, (x0, y0), mask)

    d = ImageDraw.Draw(base_img)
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


def draw_title_block(base_img: Image.Image, draw: ImageDraw.ImageDraw, box: Tuple[int, int, int, int]) -> None:
    x0, y0, x1, y1 = box
    draw_title_banner(base_img, box)

    inner_x0 = x0 + CARD_PAD_X
    inner_x1 = x1 - CARD_PAD_X
    inner_w = inner_x1 - inner_x0

    f_title = fit_font_single_line(draw, TITLE_TEXT, inner_w, FONT_HEADER, FONT_MIN, bold=True)
    bold_used = Path(FONT_BOLD_CANDIDATES[0]).exists()

    bbox = draw.textbbox((0, 0), TITLE_TEXT, font=f_title)
    tw = bbox[2] - bbox[0]
    bias = (bbox[1] + bbox[3]) / 2
    cx = (x0 + x1) / 2
    cy = (y0 + y1) / 2

    tx = int(cx - tw / 2)
    ty = int(cy - bias)

    draw.text((tx + 2, ty + 2), TITLE_TEXT, font=f_title, fill=(0, 0, 0, 120))
    draw_text_strong(draw, (tx, ty), TITLE_TEXT, f_title, (255, 255, 255, 255), bold_used)


# ============================================================
# Glass panel (본문 텍스트 박스)
# ============================================================
def draw_glass_panel(img: Image.Image, box: Tuple[int, int, int, int], radius: int = 30) -> None:
    x0, y0, x1, y1 = box
    bw = max(1, x1 - x0)
    bh = max(1, y1 - y0)

    # backdrop blur
    crop = img.crop((x0, y0, x1, y1)).filter(ImageFilter.GaussianBlur(radius=10))

    # tint (유리 어두운 베이스)
    tint = Image.new("RGBA", (bw, bh), (12, 16, 26, 150))
    crop = Image.alpha_composite(crop, tint)

    # top gloss
    gloss_h = max(1, int(bh * 0.45))
    gloss = _vertical_gradient((bw, gloss_h), (255, 255, 255, 35), (255, 255, 255, 0))
    crop.alpha_composite(gloss, (0, 0))

    mask = _rounded_mask((bw, bh), radius)
    _alpha_composite_with_mask(img, crop, (x0, y0), mask)

    d = ImageDraw.Draw(img)
    inset = 2
    d.rounded_rectangle(
        (x0 + inset, y0 + inset, x1 - inset, y1 - inset),
        radius=max(1, radius - inset),
        outline=(255, 255, 255, 40),
        width=1,
    )
    d.rounded_rectangle(
        (x0, y0, x1, y1),
        radius=radius,
        outline=(210, 225, 245, 90),
        width=2,
    )


def _draw_header_and_text(img: Image.Image, draw: ImageDraw.ImageDraw, date_str: str) -> None:
    x0, y0, x1, _ = SAFE
    safe_w = x1 - x0

    content_w = safe_w - (SIDE_INSET * 2)
    cx0 = x0 + SIDE_INSET
    cx1 = cx0 + content_w

    y = y0 + TOP_PAD

    # Title banner (S03/S04 동일)
    title_box = (cx0, y, cx1, y + HEADER_H)
    draw_title_block(img, draw, title_box)

    # Text block box top
    box_top = title_box[3] + GAP_AFTER_HEADER
    box_bottom_limit = CHART_Y - 24  # 그래프 위까지

    tx0 = cx0 + CARD_PAD_X
    tx1 = cx1 - CARD_PAD_X
    tw = tx1 - tx0

    # --- measure needed height first ---
    lines = load_deposit_text_lines(date_str)

    if not lines:
        msg = "예탁금·신용 잔고 데이터가 아직 준비되지 않았습니다."
        f_msg = get_font(30, bold=False)
        msg_lines = wrap_text_to_width(draw, msg, f_msg, tw, max_lines=2)
        needed_h = (len(msg_lines) * (f_msg.size + 10))
        panel_h = CARD_PAD_Y * 2 + needed_h
    else:
        date_line = lines[0]
        items = lines[1:]

        date_line_disp = f"{date_line} (D-2)" if APPEND_D_MINUS_2 else date_line
        f_title = fit_font_single_line(draw, date_line_disp, tw, FONT_TITLE, FONT_MIN, bold=True)
        title_h = measure_text(draw, date_line_disp, f_title)[1]

        f_detail = get_font(FONT_DETAIL, bold=False)
        wrapped_all: List[str] = []
        for it in items[:3]:
            text = f"{BULLET} {it}"
            wrapped = wrap_text_to_width(draw, text, f_detail, tw, max_lines=2)
            wrapped_all.extend(wrapped)

        detail_h = len(wrapped_all) * (f_detail.size + LIST_LINE_GAP)
        needed_h = title_h + GAP_DATE_TO_LIST + detail_h
        panel_h = CARD_PAD_Y * 2 + needed_h

    panel_y0 = int(box_top)
    panel_y1 = int(min(panel_y0 + panel_h, box_bottom_limit))
    panel_box = (cx0, panel_y0, cx1, panel_y1)

    # draw glass panel behind text
    draw_glass_panel(img, panel_box, radius=CARD_RADIUS)

    # --- draw text on top ---
    y = panel_y0 + CARD_PAD_Y
    if not lines:
        f_msg = get_font(30, bold=False)
        msg_lines = wrap_text_to_width(draw, "예탁금·신용 잔고 데이터가 아직 준비되지 않았습니다.", f_msg, tw, max_lines=2)
        for ln in msg_lines:
            draw.text((tx0, y), ln, font=f_msg, fill=COL_TEXT_SUB)
            y += (f_msg.size + 10)
        return

    date_line = lines[0]
    items = lines[1:]
    date_line_disp = f"{date_line} (D-2)" if APPEND_D_MINUS_2 else date_line

    f_title = fit_font_single_line(draw, date_line_disp, tw, FONT_TITLE, FONT_MIN, bold=True)
    bold_used_title = Path(FONT_BOLD_CANDIDATES[0]).exists()
    draw_text_strong(draw, (tx0, y), date_line_disp, f_title, COL_TEXT_MAIN, bold_used_title)
    _, th = measure_text(draw, date_line_disp, f_title)
    y += th + GAP_DATE_TO_LIST

    f_detail = get_font(FONT_DETAIL, bold=False)
    for it in items[:3]:
        text = f"{BULLET} {it}"
        wrapped = wrap_text_to_width(draw, text, f_detail, tw, max_lines=2)
        for ln in wrapped:
            if y + f_detail.size + LIST_LINE_GAP > panel_y1 - CARD_PAD_Y:
                return
            draw.text((tx0, y), ln, font=f_detail, fill=COL_TEXT_SUB)
            y += (f_detail.size + LIST_LINE_GAP)


def _resolve_date_for_run() -> str:
    if len(sys.argv) >= 2 and sys.argv[1].strip():
        return sys.argv[1].strip()
    if FORCE_DATE and FORCE_DATE.strip():
        return FORCE_DATE.strip()
    return get_report_iso_date()


def render(date_str: str) -> str:
    img = _load_base_bg()

    # ✅ 우측 상단 날짜(다른 페이지와 동일)
    draw_header_date(img, date_str)

    draw = ImageDraw.Draw(img)

    # ✅ 제목 + 본문(유리 박스)
    _draw_header_and_text(img, draw, date_str)

    # ✅ 그래프는 원본 그대로 유지(박스 추가/스타일 변경 없음)
    liquidity_path = SNAPSHOT_DIR / LIQUIDITY_JSON_NAME
    rows = _load_liquidity_rows(liquidity_path)

    chart = _plot_liquidity_to_rgba(rows, CHART_W, CHART_H)
    img.paste(chart, (CHART_X, CHART_Y), chart)

    _draw_footer(draw)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_path = OUT_DIR / OUT_NAME.format(date=date_str)

    _safe_save_png(img, out_path)
    return str(out_path)


def main() -> None:
    date_str = _resolve_date_for_run()
    out = render(date_str)
    print(out)


if __name__ == "__main__":
    main()
