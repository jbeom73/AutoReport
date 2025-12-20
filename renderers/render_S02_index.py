# report_builder_section_2.py  (S02)
from __future__ import annotations

import json
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFont, ImageFilter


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

from config import BASE_DIR, SNAPSHOT_DIR, REPORT_DIR  # noqa: E402  # pylint: disable=wrong-import-position


def _pick_first_existing(paths: List[Path]) -> Optional[Path]:
    for p in paths:
        if p.exists():
            return p
    return None


# ============================================================
# [USER CONFIG] ✅ 설정은 여기만
# ============================================================

FORCE_DATE = "2025-12-19"

# 입력 배경 이미지 (YouTube 폴더 내)
BASE_IMG_NAME = "S02_body_BASE_1080X1920.png"

# 출력 (YouTube 폴더로 통일)
OUT_DIR = BASE_DIR / "YouTube"
OUT_NAME = "{date}_S02_index.png"

# ✅ 제목(상단 배너) 텍스트 (날짜 제거! 날짜는 헤더 우측으로 고정)
TITLE_FIXED_TEMPLATE = "한국증시 마감지수"

# 캔버스 / SAFE
W, H = 1080, 1920
SAFE = (90, 300, 990, 1670)  # x0,y0,x1,y1 (절대 침범 금지)

# 카드 폭(좌우 동일 폭 중앙정렬)
CARD_W = 860

# 세로 간격
GAP_TITLE_TO_INDEX = 54
GAP_INDEX_TO_FLOW1 = 52
GAP_FLOW1_TO_FLOW2 = 36

# 카드 패딩
CARD_PAD = 26
TITLE_PAD_Y = 26

# 카드 라운드
CARD_RADIUS = 30

# === 글래스(유리) 카드 스타일 ===
# 카드 내부 fill (반투명)
GLASS_FILL = (20, 30, 55, 120)            # 어두운 유리
GLASS_FILL_STRONG = (18, 32, 70, 135)     # 타이틀 카드용 조금 진하게
# 상단 하이라이트(유리 느낌)
GLASS_HI_TOP = (255, 255, 255, 40)
GLASS_HI_BOT = (255, 255, 255, 0)

# 테두리(너무 튀지 않게, 카드/배너 내부 계열)
BORDER_COL = (160, 175, 200, 55)
BORDER_W = 2
INNER_STROKE_COL = (255, 255, 255, 20)
INNER_STROKE_W = 1

# 표/그리드 선 (더 밝게)
GRID_COL = (225, 235, 250, 130)  # ✅ 밝게
GRID_W = 2
ROW_LINE_W = 1

# 수급 그래프 0축 세로선 (더 밝게)
FLOW_AXIS_COL = (240, 245, 255, 170)  # ✅ 더 밝게
FLOW_AXIS_W = 2

# 텍스트 컬러
TXT_MAIN = (238, 238, 242, 255)
TXT_SUB = (215, 220, 232, 255)

# 등락 컬러
COL_UP = (255, 120, 120, 255)
COL_DOWN = (120, 170, 255, 255)

# 폰트
FONT_REG_PATHS = [
    r"C:\Windows\Fonts\malgun.ttf",
    r"C:\Windows\Fonts\malgunsl.ttf",
    r"C:\Windows\Fonts\arial.ttf",
]
FONT_BOLD_PATHS = [
    r"C:\Windows\Fonts\malgunbd.ttf",
    r"C:\Windows\Fonts\malgun.ttf",
]

# 폰트 기본 크기
FS_TITLE_MAIN = 60     # ✅ 타이틀 크게
FS_TABLE_TITLE = 34
FS_HEAD = 34
FS_BODY = 38

# 수급 카드 높이
FLOW_H_BASE = 240
FLOW_H = int(FLOW_H_BASE * 1.5)

# 카드 높이(기본값, 필요 시 자동 스케일)
TITLE_H_BASE = 190
INDEX_H_BASE = 320
FLOW_CARD_H_BASE = FLOW_H

BOTTOM_RESERVE = 0

# ------------------------------------------------------------
# ✅ 헤더(로고 있는 상단) 우측 날짜 배치
# ------------------------------------------------------------
HEADER_DATE_ENABLED = True
HEADER_DATE_FORMAT = "YY.MM.DD"     # "YYYY.MM.DD" 도 가능
HEADER_DATE_FS = 50
HEADER_DATE_RIGHT_MARGIN = 90       # 우측 여백 (SAFE 우측 감각)
HEADER_DATE_Y = 135                 # 상단에서 내려오는 위치 (필요 시 조절)
HEADER_DATE_FILL = (238, 238, 242, 235)
HEADER_DATE_SHADOW = (0, 0, 0, 120)
HEADER_DATE_SHADOW_DXY = (2, 2)
# ✅ 캡션 박스(날짜 pill) 완전 제거
HEADER_DATE_PILL = False


# ============================================================
# Utils
# ============================================================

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
    return json.loads(_strip_json_fences(_read_text(path)))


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


def text_w(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont) -> float:
    return draw.textlength(text, font=font)


def fit_font(
    draw: ImageDraw.ImageDraw,
    text: str,
    max_w: int,
    start: int,
    min_s: int,
    bold: bool = False
) -> ImageFont.FreeTypeFont:
    s = start
    while s >= min_s:
        f = load_font(s, bold=bold)
        if text_w(draw, text, f) <= max_w:
            return f
        s -= 2
    return load_font(min_s, bold=bold)


def clamp_int(v: float, a: int, b: int) -> int:
    return int(max(a, min(b, int(v))))


def fmt_date_header(date_str: str, fmt: str = "YY.MM.DD") -> str:
    # date_str: "2025-12-18"
    y, m, d = date_str.split("-")
    if fmt.upper() == "YYYY.MM.DD":
        return f"{y}.{m}.{d}"
    return f"{y[2:]}.{m}.{d}"


def draw_header_date(img: Image.Image, date_str: str) -> None:
    if not HEADER_DATE_ENABLED:
        return
    draw = ImageDraw.Draw(img)
    text = fmt_date_header(date_str, HEADER_DATE_FORMAT)
    f = load_font(int(HEADER_DATE_FS), bold=True)

    x_right = W - HEADER_DATE_RIGHT_MARGIN
    y = HEADER_DATE_Y

    tw = draw.textlength(text, font=f)
    x = int(x_right - tw)

    # shadow
    dx, dy = HEADER_DATE_SHADOW_DXY
    draw.text((x + dx, y + dy), text, font=f, fill=HEADER_DATE_SHADOW)
    draw.text((x, y), text, font=f, fill=HEADER_DATE_FILL)


def _alpha_composite_with_mask(dst: Image.Image, src: Image.Image, xy: Tuple[int, int], mask_l: Image.Image) -> None:
    """
    Pillow alpha_composite는 mask를 직접 못 받으므로,
    src를 mask로 잘라낸 임시 RGBA를 만든 뒤 dst에 합성한다.
    """
    tmp = Image.new("RGBA", src.size, (0, 0, 0, 0))
    tmp.paste(src, (0, 0), mask_l)   # mask_l: 'L'
    dst.alpha_composite(tmp, xy)


# ============================================================
# Glass drawing helpers (틈/구멍 방지: 마스크로 꽉 채워서 paste)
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

def draw_glass_card(img: Image.Image, box: Tuple[int, int, int, int], fill_rgba: Tuple[int, int, int, int]) -> None:
    x0, y0, x1, y1 = box
    w = max(1, x1 - x0)
    h = max(1, y1 - y0)

    # base fill
    base = Image.new("RGBA", (w, h), fill_rgba)

    # top highlight gradient
    hi_h = max(1, int(h * 0.55))
    hi = _vertical_gradient((w, hi_h), GLASS_HI_TOP, GLASS_HI_BOT)
    base.alpha_composite(hi, (0, 0))

    # rounded mask
    mask = _rounded_mask((w, h), CARD_RADIUS)

    # drop shadow (바깥으로만)
    shadow = Image.new("RGBA", (w, h), (0, 0, 0, 170))
    shadow_mask = mask.filter(ImageFilter.GaussianBlur(radius=8))
    _alpha_composite_with_mask(img, shadow, (x0 + 0, y0 + 10), shadow_mask)

    # card paste (틈 없음)
    _alpha_composite_with_mask(img, base, (x0, y0), mask)

    # strokes
    d = ImageDraw.Draw(img)
    inset = 2

    d.rounded_rectangle(
        (x0 + inset, y0 + inset, x1 - inset, y1 - inset),
        radius=max(1, CARD_RADIUS - inset),
        outline=INNER_STROKE_COL,
        width=INNER_STROKE_W,
    )

    d.rounded_rectangle(
        (x0, y0, x1, y1),
        radius=CARD_RADIUS,
        outline=BORDER_COL,
        width=BORDER_W,
    )

def draw_title_banner(img: Image.Image, box: Tuple[int, int, int, int]) -> None:
    x0, y0, x1, y1 = box
    w = max(1, x1 - x0)
    h = max(1, y1 - y0)

    # 좌->우 그라데이션 배너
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

    # top highlight
    hi_h = max(1, int(h * 0.55))
    hi = _vertical_gradient((w, hi_h), (255, 255, 255, 45), (255, 255, 255, 0))
    banner.alpha_composite(hi, (0, 0))

    mask = _rounded_mask((w, h), CARD_RADIUS)

    # shadow
    shadow = Image.new("RGBA", (w, h), (0, 0, 0, 180))
    shadow_mask = mask.filter(ImageFilter.GaussianBlur(radius=10))
    _alpha_composite_with_mask(img, shadow, (x0 + 0, y0 + 12), shadow_mask)

    # banner paste
    _alpha_composite_with_mask(img, banner, (x0, y0), mask)

    # strokes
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


def draw_text_bold_safe(
    draw: ImageDraw.ImageDraw,
    xy: Tuple[float, float],
    text: str,
    font: ImageFont.ImageFont,
    fill: Tuple[int, int, int, int],
    force_stroke_if_not_bold: bool = False,
) -> None:
    use_stroke = 0
    if force_stroke_if_not_bold:
        fp = getattr(font, "path", "") or ""
        if ("malgunbd" not in fp.lower()) and ("bold" not in fp.lower()):
            use_stroke = 2

    draw.text(
        xy,
        text,
        font=font,
        fill=fill,
        stroke_width=use_stroke,
        stroke_fill=fill,
    )


# ============================================================
# Data formatting
# ============================================================

def fmt_index_row(idx: Dict[str, Any]) -> Dict[str, Any]:
    if not idx:
        return {"close": "-", "chg": "-", "rate": "-", "cls": ""}

    try:
        close_val = float(idx.get("close", 0.0))
        ch = float(idx.get("change", 0.0))
        ch_rate = float(idx.get("change_rate", 0.0))
    except (TypeError, ValueError):
        return {"close": "-", "chg": "-", "rate": "-", "cls": ""}

    close_str = f"{close_val:,.1f}"
    ch_str = f"{ch:+,.1f}"
    rate_str = f"{ch_rate:+.2f}%"

    if ch_rate > 0:
        cls = "up"
    elif ch_rate < 0:
        cls = "down"
    else:
        cls = ""
    return {"close": close_str, "chg": ch_str, "rate": rate_str, "cls": cls, "rate_val": ch_rate}


def fmt_net_krw(raw: Any) -> Dict[str, Any]:
    try:
        v = float(raw or 0.0)
    except (TypeError, ValueError):
        v = 0.0

    abs_v = abs(v)
    sign = "+" if v > 0 else "-" if v < 0 else ""

    if abs_v >= 1e12:
        num = abs_v / 1e12
        text = f"{sign}{num:.2f}조"
    else:
        num = abs_v / 1e8
        text = f"{sign}{num:,.0f}억" if sign else f"{num:,.0f}억"

    cls = "up" if v > 0 else "down" if v < 0 else ""
    return {"text": text, "cls": cls, "value": v}


# ============================================================
# Drawing blocks
# ============================================================

def draw_index_table(
    img: Image.Image,
    box: Tuple[int, int, int, int],
    title: str,
    headers: List[str],
    rows: List[List[str]],
    row_cls: List[str],
    scale: float,
) -> None:
    # glass background
    draw_glass_card(img, box, GLASS_FILL)

    draw = ImageDraw.Draw(img)
    x0, y0, x1, y1 = box

    pad = int(CARD_PAD * scale)
    ix0, iy0, ix1, iy1 = x0 + pad, y0 + pad, x1 - pad, y1 - pad

    f_title = load_font(int(FS_TABLE_TITLE * scale), bold=True)
    f_head = load_font(int(FS_HEAD * scale), bold=True)
    f_body = load_font(int(FS_BODY * scale), bold=False)
    f_body_bold = load_font(int(FS_BODY * scale), bold=True)

    draw_text_bold_safe(draw, (ix0, iy0), title, f_title, TXT_MAIN, force_stroke_if_not_bold=True)

    title_h = int(f_title.size + 16 * scale)
    table_top = iy0 + title_h
    table_bottom = iy1
    table_h = table_bottom - table_top

    n_rows = len(rows)
    n_cols = len(headers)
    if n_rows <= 0 or n_cols <= 0 or table_h <= 10:
        return

    head_h = clamp_int(table_h * 0.30, int(68 * scale), int(92 * scale))
    body_h = (table_h - head_h) / max(n_rows, 1)

    ratios = [0.22, 0.34, 0.22, 0.22] if n_cols == 4 else [1.0 / n_cols] * n_cols

    tw = ix1 - ix0
    xs = [ix0]
    acc = ix0
    for r in ratios[:-1]:
        acc += int(tw * r)
        xs.append(acc)
    xs.append(ix1)

    # ✅ grid brighter
    draw.line((ix0, table_top, ix1, table_top), fill=GRID_COL, width=GRID_W)
    draw.line((ix0, table_top + head_h, ix1, table_top + head_h), fill=GRID_COL, width=GRID_W)
    for cx in xs[1:-1]:
        draw.line((cx, table_top, cx, table_bottom), fill=GRID_COL, width=GRID_W)

    for j, htxt in enumerate(headers):
        cx0, cx1 = xs[j], xs[j + 1]
        cw = cx1 - cx0
        py = table_top + (head_h - f_head.size) / 2 - 2
        if j == 0:
            draw_text_bold_safe(draw, (cx0 + 14, py), htxt, f_head, TXT_SUB, force_stroke_if_not_bold=True)
        else:
            ww = text_w(draw, htxt, f_head)
            px = cx0 + cw / 2 - ww / 2
            draw_text_bold_safe(draw, (px, py), htxt, f_head, TXT_SUB, force_stroke_if_not_bold=True)

    for i in range(n_rows):
        ry0 = table_top + head_h + int(i * body_h)
        ry1 = table_top + head_h + int((i + 1) * body_h)
        draw.line((ix0, ry1, ix1, ry1), fill=GRID_COL, width=ROW_LINE_W)

        cls = row_cls[i] if i < len(row_cls) else ""
        col_delta = COL_UP if cls == "up" else COL_DOWN if cls == "down" else TXT_MAIN

        row = rows[i]
        for j in range(n_cols):
            val = row[j] if j < len(row) else ""
            cx0, cx1 = xs[j], xs[j + 1]
            py = ry0 + (ry1 - ry0 - f_body.size) / 2 - 2

            if j == 0:
                px = cx0 + 14
                draw_text_bold_safe(draw, (px, py), val, f_body_bold, TXT_MAIN, force_stroke_if_not_bold=True)
                continue

            # ✅ 숫자 컬럼은 무조건 bold 폰트 사용
            use_font = f_body_bold

            fill = col_delta if j in (2, 3) else TXT_MAIN

            # 숫자 컬럼은 bold로
            use_font = f_body_bold if j in (1, 2, 3) else f_body

            ww = text_w(draw, val, f_body)
            px = cx1 - 14 - ww

            draw_text_bold_safe(draw, (px, py), val, use_font, fill, force_stroke_if_not_bold=True)

           # draw.text((px, py), val, font=f_body, fill=fill)


def draw_flow_card(
    img: Image.Image,
    box: Tuple[int, int, int, int],
    market_label: str,
    foreign: Dict[str, Any],
    inst: Dict[str, Any],
    scale: float,
) -> None:
    draw_glass_card(img, box, GLASS_FILL)

    draw = ImageDraw.Draw(img)
    x0, y0, x1, y1 = box

    pad = int(CARD_PAD * scale)
    ix0, iy0, ix1, iy1 = x0 + pad, y0 + pad, x1 - pad, y1 - pad

    f_title = load_font(int(FS_TABLE_TITLE * scale), bold=True)
    f_row_label = load_font(int(FS_BODY * scale), bold=True)
    f_val = load_font(int(FS_BODY * scale), bold=False)
    f_val_bold = load_font(int(FS_BODY * scale), bold=True)

    title = f"{market_label} 수급 (외국인·기관)"
    draw_text_bold_safe(draw, (ix0, iy0), title, f_title, TXT_MAIN, force_stroke_if_not_bold=True)

    top = iy0 + int(f_title.size + 18 * scale)
    bottom = iy1

    row_gap = int(18 * scale)
    row_h = int(((bottom - top) - row_gap) / 2)
    row_h = max(row_h, int(50 * scale))

    label_w = int(150 * scale)
    val_w = int(150 * scale)
    bar_x0 = ix0 + label_w + int(10 * scale)
    bar_x1 = ix1 - val_w - int(10 * scale)

    bar_cx = (bar_x0 + bar_x1) // 2
    half_w = max(4, (bar_x1 - bar_x0) // 2)

    v_f = float(foreign.get("value", 0.0) or 0.0)
    v_i = float(inst.get("value", 0.0) or 0.0)
    vmax = max(abs(v_f), abs(v_i), 1.0)

    def _bar_color(v: float) -> Tuple[int, int, int, int]:
        if v > 0:
            return (COL_UP[0], COL_UP[1], COL_UP[2], 180)
        elif v < 0:
            return (COL_DOWN[0], COL_DOWN[1], COL_DOWN[2], 180)
        return (GRID_COL[0], GRID_COL[1], GRID_COL[2], 140)

    def _draw_one_row(y: int, label: str, info: Dict[str, Any]) -> None:
        v = float(info.get("value", 0.0) or 0.0)
        txt = str(info.get("text", "0"))
        cls = info.get("cls", "")

        cy = y + row_h // 2

        draw_text_bold_safe(
            draw,
            (ix0, cy - f_row_label.size / 2 - 1),
            label,
            f_row_label,
            TXT_SUB,
            force_stroke_if_not_bold=True,
        )

        fill = COL_UP if cls == "up" else COL_DOWN if cls == "down" else TXT_MAIN
        twv = text_w(draw, txt, f_val_bold)
        draw.text((ix1 - twv, cy - f_val_bold.size / 2 - 1), txt, font=f_val_bold, fill=fill)

        frac = min(1.0, abs(v) / vmax)
        bw = int(half_w * frac)

        by0 = y + int(row_h * 0.36)
        by1 = y + int(row_h * 0.64)

        # ✅ 0축 세로선(더 밝게)
        draw.line((bar_cx, by0 - 6, bar_cx, by1 + 6), fill=FLOW_AXIS_COL, width=FLOW_AXIS_W)

        if bw <= 0:
            return

        if v > 0:
            bx0 = bar_cx
            bx1 = min(bar_cx + bw, bar_x1)
        elif v < 0:
            bx0 = max(bar_cx - bw, bar_x0)
            bx1 = bar_cx
        else:
            return

        r = int(10 * scale)
        r = min(r, max(1, (bx1 - bx0) // 2))

        draw.rounded_rectangle(
            (bx0, by0, bx1, by1),
            radius=r,
            fill=_bar_color(v),
            outline=None,
        )

    y1r = top
    y2r = top + row_h + row_gap
    _draw_one_row(y1r, "외국인", foreign)
    _draw_one_row(y2r, "기관", inst)


def _resolve_base_img() -> Path:
    yt = BASE_DIR / "YouTube"
    candidates = [
        yt / BASE_IMG_NAME,
        yt / BASE_IMG_NAME.replace("X", "x"),
        yt / BASE_IMG_NAME.replace("x", "X"),
    ]
    p = _pick_first_existing(candidates)
    if not p:
        raise FileNotFoundError(f"[FATAL] BASE_IMG not found. tried: {[str(x) for x in candidates]}")
    return p


# ============================================================
# Render
# ============================================================

def render(date_str: str) -> str:
    base_path = _resolve_base_img()

    OUT_DIR.mkdir(parents=True, exist_ok=True)

    snap_path = SNAPSHOT_DIR / f"{date_str}.json"
    if not snap_path.exists():
        raise FileNotFoundError(f"[FATAL] snapshot json not found: {snap_path}")

    log(f"BASE_IMG     : {base_path}")
    log(f"SNAPSHOT_JSON: {snap_path}")

    snapshot = load_json(snap_path)

    title_text = TITLE_FIXED_TEMPLATE.strip()
    if not title_text:
        raise RuntimeError("[FATAL] TITLE_FIXED_TEMPLATE이 비었습니다.")

    idx = snapshot.get("index", {}) or {}
    flow = snapshot.get("flow", {}) or {}

    kospi = fmt_index_row(idx.get("KOSPI") or {})
    kosdaq = fmt_index_row(idx.get("KOSDAQ") or {})

    fk = flow.get("KOSPI") or {}
    fq = flow.get("KOSDAQ") or {}

    kospi_foreign = fmt_net_krw(fk.get("foreign"))
    kospi_inst = fmt_net_krw(fk.get("institution"))
    kosdaq_foreign = fmt_net_krw(fq.get("foreign"))
    kosdaq_inst = fmt_net_krw(fq.get("institution"))

    img = Image.open(base_path).convert("RGBA")
    if img.size != (W, H):
        log(f"[WARN] base image size is {img.size}, expected {(W, H)}. 그대로 진행합니다.")

    # ✅ 헤더 우측 날짜 (캡션 박스 없음)
    draw_header_date(img, date_str)

    draw = ImageDraw.Draw(img)
    sx0, sy0, sx1, sy1 = SAFE
    safe_w = sx1 - sx0
    safe_h = sy1 - sy0

    card_w = min(CARD_W, safe_w)
    card_x0 = sx0 + (safe_w - card_w) // 2
    card_x1 = card_x0 + card_w

    desired = (
        TITLE_H_BASE
        + GAP_TITLE_TO_INDEX
        + INDEX_H_BASE
        + GAP_INDEX_TO_FLOW1
        + FLOW_CARD_H_BASE
        + GAP_FLOW1_TO_FLOW2
        + FLOW_CARD_H_BASE
    )
    available = safe_h - BOTTOM_RESERVE
    scale = min(1.0, available / max(1, desired))

    title_h = max(120, int(TITLE_H_BASE * scale))
    index_h = max(240, int(INDEX_H_BASE * scale))
    flow_h = max(220, int(FLOW_CARD_H_BASE * scale))

    gap_t_i = int(GAP_TITLE_TO_INDEX * scale)
    gap_i_f1 = int(GAP_INDEX_TO_FLOW1 * scale)
    gap_f1_f2 = int(GAP_FLOW1_TO_FLOW2 * scale)

    group_h = title_h + gap_t_i + index_h + gap_i_f1 + flow_h + gap_f1_f2 + flow_h
    available2 = safe_h - BOTTOM_RESERVE
    if group_h > available2:
        shrink = group_h - available2
        for _ in range(3):
            if shrink <= 0:
                break
            take = min(shrink, gap_t_i // 2)
            gap_t_i -= take
            shrink -= take
            take = min(shrink, gap_i_f1 // 2)
            gap_i_f1 -= take
            shrink -= take
            take = min(shrink, gap_f1_f2 // 2)
            gap_f1_f2 -= take
            shrink -= take
        group_h = title_h + gap_t_i + index_h + gap_i_f1 + flow_h + gap_f1_f2 + flow_h
        if group_h > available2:
            raise RuntimeError(f"[FATAL] bottom space too small: avail={available2}px < need={group_h}px. Reduce heights.")

    # ✅ 가운데 정렬 배치(상단 쏠림 방지)
    start_y = sy0 + (available2 - group_h) // 2
    start_y = max(sy0, start_y)
    if start_y + group_h > sy1 - BOTTOM_RESERVE:
        start_y = sy1 - BOTTOM_RESERVE - group_h
    start_y = max(sy0, start_y)

    y = start_y
    title_box = (card_x0, y, card_x1, y + title_h)
    y += title_h + gap_t_i
    index_box = (card_x0, y, card_x1, y + index_h)
    y += index_h + gap_i_f1
    flow1_box = (card_x0, y, card_x1, y + flow_h)
    y += flow_h + gap_f1_f2
    flow2_box = (card_x0, y, card_x1, y + flow_h)

    # --------------------------------------------------------
    # Title banner (날짜 없음. 캡션 박스 없음)
    # --------------------------------------------------------
    draw_title_banner(img, title_box)

    tx0, ty0, tx1, ty1 = title_box
    max_w = (tx1 - tx0) - int(2 * CARD_PAD * scale)

    f_main = fit_font(draw, title_text, max_w, int(FS_TITLE_MAIN * scale), int(44 * scale), bold=True)
    bbox = draw.textbbox((0, 0), title_text, font=f_main)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]

    cx = (tx0 + tx1) / 2
    cy = (ty0 + ty1) / 2

    bias = (bbox[1] + bbox[3]) / 2  # bbox 중심(0 기준)

    y_text = cy - bias  # 박스 중심(cy)에 bbox 중심을 맞춤
    x = cx - tw / 2

    # shadow
    draw.text((x + 2, y_text + 2), title_text, font=f_main, fill=(0, 0, 0, 140))
    draw_text_bold_safe(draw, (x, y_text), title_text, f_main, TXT_MAIN, force_stroke_if_not_bold=True)

    # --------------------------------------------------------
    # Index table
    # --------------------------------------------------------
    headers = ["구분", "지수", "등락(pt)", "등락률"]
    rows = [
        ["KOSPI", kospi["close"], kospi["chg"], kospi["rate"]],
        ["KOSDAQ", kosdaq["close"], kosdaq["chg"], kosdaq["rate"]],
    ]
    row_cls = [kospi["cls"], kosdaq["cls"]]
    draw_index_table(img, index_box, "주요 지수 마감", headers, rows, row_cls, scale=scale)

    # --------------------------------------------------------
    # Flow cards
    # --------------------------------------------------------
    draw_flow_card(img, flow1_box, "KOSPI", kospi_foreign, kospi_inst, scale=scale)
    draw_flow_card(img, flow2_box, "KOSDAQ", kosdaq_foreign, kosdaq_inst, scale=scale)

    out_path = OUT_DIR / OUT_NAME.format(date=date_str)

    # ✅ RGB로 저장(투명 PNG로 인한 흰 배경/틈 문제 방지)
    img.convert("RGB").save(out_path, "PNG")

    log(f"DONE -> {out_path}")
    return str(out_path)


def main() -> None:
    date_str = sys.argv[1].strip() if len(sys.argv) >= 2 else FORCE_DATE
    if not date_str:
        raise RuntimeError("date_str is empty. FORCE_DATE 또는 실행 인자를 확인하세요.")
    render(date_str)


if __name__ == "__main__":
    main()
