# sector_investor_chart.py
from __future__ import annotations

from typing import Dict, Any, List, Tuple
import os
from pathlib import Path
import json

import numpy as np
import matplotlib as mpl
import matplotlib.pyplot as plt

from config import SNAPSHOT_DIR, get_run_trade_date
from sector_filter import is_industry_sector

# ================================
# Matplotlib 전역 설정
# ================================
mpl.rcParams["font.family"] = "Malgun Gothic"   # 한글 폰트
mpl.rcParams["axes.unicode_minus"] = False      # 마이너스 깨짐 방지

mpl.rcParams['font.size'] = 15
mpl.rcParams['axes.titlesize'] = 15
mpl.rcParams['axes.labelsize'] = 15
mpl.rcParams['xtick.labelsize'] = 15
mpl.rcParams['ytick.labelsize'] = 12
mpl.rcParams['axes.titlepad'] = 6

LABEL_FONTSIZE = 18
TITLE_FONTSIZE = 18
SUBTITLE_FONTSIZE = 20
VALUE_FONTSIZE = 15

BAR_HEIGHT = 0.68
INSIDE_TEXT_COLOR = "white"
INSIDE_TEXT_WEIGHT = "bold"


# ================================
# 헬퍼
# ================================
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


def _collect_sector_investor_values(
    snapshot: Dict[str, Any],
    market: str = "KOSPI",
    investor_key: str = "frgnr_netprps",
) -> List[Dict[str, Any]]:
    """
    snapshot["sector_investor"]["markets"][market] 에서
    업종별 수급 리스트를 [ {name, value, row}, ... ] 로 변환.
    """
    si = snapshot.get("sector_investor") or {}
    markets = si.get("markets") or {}
    rows = markets.get(market, []) or []

    results: List[Dict[str, Any]] = []
    for row in rows:
        name = (row.get("inds_nm_std") or row.get("inds_nm") or "").strip()
        if not name:
            continue

        # 실제 업종만 사용 (지수/스타일/대형주 등 제거)
        if not is_industry_sector(name):
            continue

        val_str = row.get(investor_key, "0")
        val = _parse_signed_int(val_str)

        results.append(
            {
                "name": name,
                "value": val,
                "row": row,
            }
        )

    return results


def _split_top3_buy_sell(
    items: List[Dict[str, Any]],
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    buys = [it for it in items if it["value"] > 0]
    sells = [it for it in items if it["value"] < 0]

    buys_sorted = sorted(buys, key=lambda x: x["value"], reverse=True)
    sells_sorted = sorted(sells, key=lambda x: x["value"])  # 가장 음수 큰 값 먼저

    top_buy = buys_sorted[:3]
    top_sell = sells_sorted[:3]

    return top_buy, top_sell


# ================================
# 메인: 외국인 + 기관 2단 패널
# ================================
def plot_foreign_institution_top3_sector_pair(
    snapshot: Dict[str, Any],
    market: str = "KOSPI",
    foreign_key: str = "frgnr_netprps",
    inst_key: str = "orgn_netprps",
    title_prefix: str | None = None,
    save_path: str | None = None,
):
    # ---------- 1) 데이터 준비: 외국인 ----------
    items_foreign = _collect_sector_investor_values(
        snapshot,
        market=market,
        investor_key=foreign_key,
    )
    if not items_foreign:
        print(f"[WARN] {market} 시장 외국인 수급 데이터가 없습니다.")
        return

    top_buy_f, top_sell_f = _split_top3_buy_sell(items_foreign)
    if not top_buy_f and not top_sell_f:
        print(f"[WARN] {market} 시장 외국인 순매수/순매도 데이터가 모두 0입니다.")
        return

    ordered_f: List[Dict[str, Any]] = []
    ordered_f.extend(top_buy_f)
    ordered_f.extend(top_sell_f[::-1])

    names_f = [it["name"] for it in ordered_f]
    values_f = [it["value"] for it in ordered_f]
    boundary_f = len(top_buy_f) if top_buy_f and top_sell_f else None

    # ---------- 2) 데이터 준비: 기관 ----------
    items_inst = _collect_sector_investor_values(
        snapshot,
        market=market,
        investor_key=inst_key,
    )
    if not items_inst:
        print(f"[WARN] {market} 시장 기관 수급 데이터가 없습니다.")
        return

    top_buy_i, top_sell_i = _split_top3_buy_sell(items_inst)
    if not top_buy_i and not top_sell_i:
        print(f"[WARN] {market} 시장 기관 순매수/순매도 데이터가 모두 0입니다.")
        return

    ordered_i: List[Dict[str, Any]] = []
    ordered_i.extend(top_buy_i)
    ordered_i.extend(top_sell_i[::-1])

    names_i = [it["name"] for it in ordered_i]
    values_i = [it["value"] for it in ordered_i]
    boundary_i = len(top_buy_i) if top_buy_i and top_sell_i else None

    # ---------- 3) x축 스케일 ----------
    max_abs_f = max(abs(v) for v in values_f) if values_f else 0
    max_abs_i = max(abs(v) for v in values_i) if values_i else 0
    max_abs = max(max_abs_f, max_abs_i) or 1
    xlim = max_abs * 1.1

    # ---------- 4) 전체에서 가장 큰 막대 ----------
    abs_all: List[tuple[float, str, int]] = []
    abs_all.extend((abs(v), "f", idx) for idx, v in enumerate(values_f))
    abs_all.extend((abs(v), "i", idx) for idx, v in enumerate(values_i))

    if abs_all:
        _, global_panel, global_index = max(abs_all, key=lambda x: x[0])
    else:
        global_panel, global_index = None, -1

    # ---------- 5) 색상 ----------
    def _build_colors(n: int) -> List[Any]:
        cmap = plt.get_cmap("RdYlGn")
        if n <= 1:
            return [cmap(0.5)] * n
        return [cmap(t) for t in np.linspace(1.0, 0.0, n)]

    colors_f = _build_colors(len(values_f))
    colors_i = _build_colors(len(values_i))

    # ---------- 6) 그림 ----------
    fig, (ax_f, ax_i) = plt.subplots(
        nrows=2,
        ncols=1,
        figsize=(10, 10),
        sharex=True,
    )

    # ========== 패널 1: 외국인 ==========
    y_pos_f = np.arange(len(names_f))
    ax_f.barh(y_pos_f, values_f, color=colors_f, height=BAR_HEIGHT)

    ax_f.set_yticks(y_pos_f)
    ax_f.set_yticklabels(names_f, fontsize=LABEL_FONTSIZE)
    ax_f.invert_yaxis()

    ax_f.axvline(0, color="black", linewidth=0.8)
    ax_f.set_xlim(-xlim, xlim)

    ax_f.set_title(f"{market} - 외국인", fontsize=TITLE_FONTSIZE, pad=6)

    offset = xlim * 0.02

    for idx, (y, v) in enumerate(zip(y_pos_f, values_f)):
        txt = f"{v:,}"
        inside = (global_panel == "f" and global_index == idx)

        if inside:
            if v >= 0:
                x = v - offset
                ha = "right"
            else:
                x = v + offset
                ha = "left"

            ax_f.text(
                x,
                y,
                txt,
                va="center",
                ha=ha,
                fontsize=VALUE_FONTSIZE,
                color=INSIDE_TEXT_COLOR,
                fontweight=INSIDE_TEXT_WEIGHT,
            )
        else:
            if v >= 0:
                ax_f.text(
                    v,
                    y,
                    " " + txt,
                    va="center",
                    ha="left",
                    fontsize=VALUE_FONTSIZE,
                )
            else:
                ax_f.text(
                    v,
                    y,
                    txt + " ",
                    va="center",
                    ha="right",
                    fontsize=VALUE_FONTSIZE,
                )

    if boundary_f is not None:
        ax_f.axhline(boundary_f - 0.5, color="grey", linestyle="--", linewidth=0.7)

    # ========== 패널 2: 기관 ==========
    y_pos_i = np.arange(len(names_i))
    ax_i.barh(y_pos_i, values_i, color=colors_i, height=BAR_HEIGHT)

    ax_i.set_yticks(y_pos_i)
    ax_i.set_yticklabels(names_i, fontsize=LABEL_FONTSIZE)
    ax_i.invert_yaxis()

    ax_i.axvline(0, color="black", linewidth=0.8)
    ax_i.set_xlim(-xlim, xlim)

    ax_i.set_title(f"{market} - 기관", fontsize=TITLE_FONTSIZE, pad=6)
    ax_i.set_xlabel("순매수(+)\n순매도(-) 금액(억)")

    for idx, (y, v) in enumerate(zip(y_pos_i, values_i)):
        txt = f"{v:,}"
        inside = (global_panel == "i" and global_index == idx)

        if inside:
            if v >= 0:
                x = v - offset
                ha = "right"
            else:
                x = v + offset
                ha = "left"

            ax_i.text(
                x,
                y,
                txt,
                va="center",
                ha=ha,
                fontsize=VALUE_FONTSIZE,
                color=INSIDE_TEXT_COLOR,
                fontweight=INSIDE_TEXT_WEIGHT,
            )
        else:
            if v >= 0:
                ax_i.text(
                    v,
                    y,
                    " " + txt,
                    va="center",
                    ha="left",
                    fontsize=VALUE_FONTSIZE,
                )
            else:
                ax_i.text(
                    v,
                    y,
                    txt + " ",
                    va="center",
                    ha="right",
                    fontsize=VALUE_FONTSIZE,
                )

    if boundary_i is not None:
        ax_i.axhline(boundary_i - 0.5, color="grey", linestyle="--", linewidth=0.7)

    if title_prefix is None:
        title_prefix = "외국인·기관 순매수/순매도 TOP3 업종"
    fig.suptitle(f"{title_prefix} ({market})", fontsize=SUBTITLE_FONTSIZE, y=0.90)

    fig.subplots_adjust(top=0.88, hspace=0.40)
    fig.tight_layout(rect=[0, 0, 1, 0.93])

    if save_path:
        out_dir = os.path.dirname(save_path)
        if out_dir and not os.path.exists(out_dir):
            os.makedirs(out_dir, exist_ok=True)
        fig.savefig(save_path, dpi=150)
        plt.close(fig)
        print(f"[INFO] 저장 완료: {save_path}")
    else:
        plt.show()


# ================================
# 단독 실행
# ================================
if __name__ == "__main__":
    target_date = get_run_trade_date()
    iso_date = target_date.strftime("%Y-%m-%d")

    snap_path: Path = SNAPSHOT_DIR / f"{iso_date}.json"
    print(f"[INFO] 기준일 스냅샷 사용: {snap_path}")

    if not snap_path.exists():
        print(f"[ERROR] 스냅샷 파일이 없습니다: {snap_path}")
    else:
        with snap_path.open("r", encoding="utf-8") as f:
            snapshot = json.load(f)

        # KOSPI
        plot_foreign_institution_top3_sector_pair(
            snapshot,
            market="KOSPI",
            save_path=f"out/sector_foreign_inst_top3_kospi_{iso_date}.png",
        )

        # KOSDAQ
        plot_foreign_institution_top3_sector_pair(
            snapshot,
            market="KOSDAQ",
            save_path=f"out/sector_foreign_inst_top3_kosdaq_{iso_date}.png",
        )
