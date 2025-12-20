# sector_investor.py
from datetime import date
import json

from kiwoom_sector_investor__bak import fetch_sector_investor_once


def main():
    today = date.today().strftime("%Y%m%d")  # 예: 20251128

    res = fetch_sector_investor_once(
        base_dt=today,
        market="KOSPI",
        amt_qty_tp="0",  # 금액기준
    )

    # 일단 통째로 찍어보고 구조부터 파악
    print("=== 최종 결과 ===")
    print(json.dumps(res, indent=2, ensure_ascii=False))

    # 여기서부터는 응답 구조 보고 파싱:
    # 예)
    # rows = res.get("output1", [])
    # for row in rows:
    #     print(row["idx_nm"], row["frgn_ntby_amt"], row["org_ntby_amt"], row["indv_ntby_amt"])


if __name__ == "__main__":
    main()
