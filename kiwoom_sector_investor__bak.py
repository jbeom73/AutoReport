# sector_investor_chart.py
from __future__ import annotations

import os
from typing import Dict, Any, List, Tuple

import numpy as np
import matplotlib as mpl
import matplotlib.pyplot as plt

from sector_filter import is_industry_sector


# ====================================
# 0) matplotlib 폰트/기본 스타일 설정
# ====================================

# 한글 폰트 & 마이너스 깨짐 방지
mpl.rcParams["font.family"] = "Malgun Gothic"  # 윈도우 기준
mpl.rcParams["axes.unicode_minus"] = False

# 기본 폰트 사이즈들
mpl.rcParams['font.size'] = 12            # 기본
mpl.rcParams['axes.titlesize'] = 15      # 축 제목
mpl.rcParams['axes.labelsize'] = 13      # x, y 라벨
mpl.rcParams['xtick.labelsize'] = 12     # x축 눈금
mpl.rcParams['ytick.labelsize'] = 12     # y축 눈금(업종명)

# 막대 그래프에서 따로 쓸 폰트 크기 상수
LABEL_FONTSIZE = 13       # 업종 이름
TITLE_FONTSIZE = 15       # 상단 패널 제목
SUBTITLE_FONTSIZE = 15    # 하단 패널 제목
VALUE_FONTSIZE = 13       # 막대 끝 숫자 라벨


# ====================================
# 1) 공통 유틸
# ====================================

def _parse_signed_int(s: str) -> int:
    """
    키움 수급 숫자 문자열("+123", "-456", "0")을 int로 변환.
    숫자 이외 문자가 섞여 있어도 숫자만 추출해서 처리.
    """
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
    snapshot에서 sector_investor 블록을 읽어서,
    특정 market(KOSPI/KOSDAQ)의 업종별 수급 리스트를
    [ {name, value, raw_row}, ... ] 형태로 반환.
    """
    sector_inv = snapshot.get("sector_investor") or {}
    markets = sector_inv.get("markets") or {}
    rows = markets.get(market, [])

    results: List[Dict[str, Any]] = []
    for row in rows:
        # 이름은 정규화 필드 우선 사용
        name = row.get("inds_nm_std") or row.get("inds_nm") or ""
        if not name:
            continue

        # 기존 sector_filter와 동일 룰로 업종만 남기기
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
    """
    value 기준으로 순매수 TOP3, 순매도 TOP3를 분리.
    - 순매수: value > 0 기준 내림차순 상위 3개
    - 순매도: value < 0 기준 오름차순(가장 음수 큰 것부터) 상위 3개
    """
    buys = [it for it in items if it["value"] > 0]
    sells = [it for it in items if it["value"] < 0]

    buys_sorted = sorted(buys, key=lambda x: x["value"], reverse=True)
    sells_sorted = sorted(sells, key=lambda x: x["value"])  # 가장 음수 큰 값부터

    top_buy = buys_sorted[:3]
    top_sell = sells_sorted[:3]

    return top_buy, top_sell


def _build_colors(n: int) -> List[Any]:
    """
    RdYlGn 컬러맵 사용:
      - y=0(위쪽)은 초록, 아래로 갈수록 노랑→빨강
    """
    cmap = plt.get_cmap("RdYlGn")
    if n <= 1:
        return [cmap(0.5)] * n
    # 위(y=0)는 1.0(초록), 아래는 0.0(빨강)
    return [cmap(t) for t in np.linspace(1.0, 0.0, n)]


def _draw_value_labels(ax, y_pos, values, max_abs: float):
    """
    숫자 라벨 배치:
      - 양수: 막대 끝에서 약간 오른쪽이지만,
              x축 오른쪽 경계선보다 조금 안쪽에서 멈추도록 cap
      - 음수: 0축 왼쪽 고정 위치 → y축/경계선과 안 겹치게
    """
    if not values:
        return

    # 현재 축 범위(이미 set_xlim 한 뒤여야 함)
    x_left, x_right = ax.get_xlim()
    span = x_right - x_left

    offset = span * 0.01         # 막대 끝에서 살짝 떨어지게
    right_margin = span * 0.04   # 오른쪽 경계선에서 이만큼 안쪽
    neg_x = 0 - span * 0.02      # 0축 왼쪽 고정 위치

    for y, v in zip(y_pos, values):
        txt = f"{v:,}"

        if v >= 0:
            # v + offset 이더라도 오른쪽 경계선까지는 가지 않게 cap
            x = min(v + offset, x_right - right_margin)
            ax.text(
                x,
                y,
                txt,
                va="center",
                ha="left",
                fontsize=VALUE_FONTSIZE,
            )
        else:
            # 항상 0 근처 왼쪽에 고정 → y축과 겹치지 않음
            ax.text(
                neg_x,
                y,
                txt,
                va="center",
                ha="right",
                fontsize=VALUE_FONTSIZE,
            )


# ====================================
# 2) 메인: 외국인 + 기관 한 장에 그리기
# ====================================

def plot_foreign_institution_top3_sector_pair(
    snapshot: Dict[str, Any],
    market: str = "KOSPI",
    foreign_key: str = "frgnr_netprps",
    inst_key: str = "orgn_netprps",
    title_prefix: str | None = None,
    save_path: str | None = None,
):
    """
    [한 장 이미지에 2개 패널]
      - 위: 외국인 순매수/순매도 TOP3 업종
      - 아래: 기관 순매수/순매도 TOP3 업종

    공통 특징:
      - 각 패널의 y축(위→아래) 순서: 순매수 1위, 2위, 3위, 순매도 3위, 2위, 1위
      - x축: 외국인/기관 모두 같은 스케일 (0을 정중앙, -max~+max 대칭)
      - 색: 위쪽 초록 → 아래쪽 빨강 (RdYlGn 컬러맵, 위=초록, 아래=빨강)
    """
    # ---------- 1) 외국인 데이터 ----------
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
    ordered_f.extend(top_buy_f)          # 순매수 1,2,3
    ordered_f.extend(top_sell_f[::-1])   # 순매도 3,2,1

    names_f = [it["name"] for it in ordered_f]
    values_f = [it["value"] for it in ordered_f]
    boundary_f = len(top_buy_f) if top_buy_f and top_sell_f else None

    # ---------- 2) 기관 데이터 ----------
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

    # ---------- 3) x축 스케일(공통) ----------
    max_abs_f = max(abs(v) for v in values_f) if values_f else 0
    max_abs_i = max(abs(v) for v in values_i) if values_i else 0
    max_abs = max(max_abs_f, max_abs_i) or 1
    xlim = max_abs * 1.1

    # ---------- 4) 색상 ----------
    colors_f = _build_colors(len(values_f))
    colors_i = _build_colors(len(values_i))

    # ---------- 5) 그림/축 ----------
    fig, (ax_f, ax_i) = plt.subplots(
        nrows=2,
        ncols=1,
        figsize=(10, 7),
        sharex=True,
    )

    # ===== 상단: 외국인 =====
    y_pos_f = np.arange(len(names_f))
    ax_f.barh(y_pos_f, values_f, color=colors_f)

    ax_f.set_yticks(y_pos_f)
    ax_f.set_yticklabels(names_f, fontsize=LABEL_FONTSIZE)
    ax_f.invert_yaxis()

    ax_f.axvline(0, color="black", linewidth=0.8)
    ax_f.set_xlim(-xlim, xlim)

    if title_prefix is None:
        title_prefix = "외국인·기관 순매수/순매도 TOP3 업종"
    ax_f.set_title(f"{title_prefix} ({market}) - 외국인", fontsize=TITLE_FONTSIZE)

    _draw_value_labels(ax_f, y_pos_f, values_f, max_abs)

    if boundary_f is not None:
        ax_f.axhline(boundary_f - 0.5, color="grey", linestyle="--", linewidth=0.7)

    # ===== 하단: 기관 =====
    y_pos_i = np.arange(len(names_i))
    ax_i.barh(y_pos_i, values_i, color=colors_i)

    ax_i.set_yticks(y_pos_i)
    ax_i.set_yticklabels(names_i, fontsize=LABEL_FONTSIZE)
    ax_i.invert_yaxis()

    ax_i.axvline(0, color="black", linewidth=0.8)
    ax_i.set_xlim(-xlim, xlim)

    ax_i.set_title(f"{market} - 기관", fontsize=SUBTITLE_FONTSIZE)
    ax_i.set_xlabel("순매수(+)\n순매도(-) 금액(억)", fontsize=LABEL_FONTSIZE)

    _draw_value_labels(ax_i, y_pos_i, values_i, max_abs)

    if boundary_i is not None:
        ax_i.axhline(boundary_i - 0.5, color="grey", linestyle="--", linewidth=0.7)

    fig.tight_layout()

    # ---------- 6) 저장 or 표시 ----------
    if save_path:
        out_dir = os.path.dirname(save_path)
        if out_dir and not os.path.exists(out_dir):
            os.makedirs(out_dir, exist_ok=True)
        fig.savefig(save_path, dpi=150)
        plt.close(fig)
        print(f"[INFO] 저장 완료: {save_path}")
    else:
        plt.show()


# ====================================
# 3) 단독 디버그 실행용
# ====================================

if __name__ == "__main__":
    import json
    from pathlib import Path
    from config import SNAPSHOT_DIR  # 프로젝트 기존 설정 사용

    snap_path = Path(SNAPSHOT_DIR) / "2025-12-01.json"  # 테스트용
    with snap_path.open("r", encoding="utf-8") as f:
        snapshot = json.load(f)

    # KOSPI
    plot_foreign_institution_top3_sector_pair(
        snapshot,
        market="KOSPI",
        save_path="out/sector_foreign_inst_top3_kospi.png",
    )

    # KOSDAQ
    plot_foreign_institution_top3_sector_pair(
        snapshot,
        market="KOSDAQ",
        save_path="out/sector_foreign_inst_top3_kosdaq.png",
    )
