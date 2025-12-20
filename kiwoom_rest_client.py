from __future__ import annotations

import os
import json
from typing import Any, Dict, Optional

import requests
from dotenv import load_dotenv

# =========================================================
# 기본 설정
# =========================================================

BASE_URL = "https://api.kiwoom.com"

DEBUG = False  # [NEW] 디버그 출력 on/off 스위치



# secret_config 우선 사용, 없으면 환경변수
try:
    from secret_config import KIWOOM_APP_KEY, KIWOOM_SECRET_KEY
except ImportError:
    KIWOOM_APP_KEY = None
    KIWOOM_SECRET_KEY = None


# =========================================================
# 1) OAuth 토큰 발급 (/oauth2/token)
# =========================================================

def get_access_token() -> str:
    """
    키움 REST 접근토큰 발급.

    반환: '순수 토큰 문자열'
      예) 'cRh820WbUSrwjWv8...'
    → 실제 API 호출 시에는 반드시
      'authorization': f'Bearer {token}'
      형태로 헤더에 붙여야 한다.
    """
    load_dotenv()

    appkey = KIWOOM_APP_KEY or os.getenv("KIWOOM_APP_KEY")
    secretkey = KIWOOM_SECRET_KEY or os.getenv("KIWOOM_SECRET_KEY")

    if not appkey or not secretkey:
        raise RuntimeError(
            "키움 키가 없습니다.\n"
            "- secret_config.py에 KIWOOM_APP_KEY / KIWOOM_SECRET_KEY 상수를 넣거나\n"
            "- 환경변수 KIWOOM_APP_KEY / KIWOOM_SECRET_KEY 를 설정하세요."
        )

    url = f"{BASE_URL}/oauth2/token"
    body = {
        "grant_type": "client_credentials",
        "appkey": appkey,
        "secretkey": secretkey,
    }
    headers = {
        "Content-Type": "application/json;charset=UTF-8",
    }

    resp = requests.post(url, headers=headers, json=body, timeout=10)
    status = resp.status_code

    try:
        data = resp.json()
    except Exception:
        raise RuntimeError(
            f"토큰 응답 JSON 파싱 실패 (status={status}, body={resp.text!r})"
        )

    if DEBUG:  # [CHANGE]
        print("=== 토큰 발급 응답 ===")
        print("Status:", status)
        print("Body(JSON):", json.dumps(data, indent=2, ensure_ascii=False))

    # 키움 REST 표준 응답 체크
    if data.get("return_code") != 0:
        raise RuntimeError(
            f"토큰 발급 실패: return_code={data.get('return_code')}, "
            f"return_msg={data.get('return_msg')}"
        )

    token = data.get("token")
    if not token:
        raise RuntimeError(
            f"토큰 응답에 'token' 키가 없습니다.\n"
            f"data={data}"
        )

    return token


# =========================================================
# 2) 공통 REST 호출 유틸 (차트 엔드포인트)
#    - /api/dostk/chart : 차트/기관·외국인/업종 차트 TR 공통
# =========================================================

def _request_kiwoom_chart(
    api_id: str,
    body: Dict[str, Any],
    *,
    token: Optional[str] = None,
    cont_yn: str = "N",
    next_key: str = "",
    timeout: int = 10,
) -> Dict[str, Any]:
    """
    키움 REST '차트' 공통 엔드포인트 호출.

    - URL    : https://api.kiwoom.com/api/dostk/chart
    - Header : authorization, api-id, (cont-yn, next-key)
    - Body   : TR별로 상이 (키움 REST 가이드 참고)

    api_id 예시:
      - ka10060 : 종목별투자자기관별차트요청
      - ka10064 : 주식틱차트조회요청
      - ka20004 : 업종분봉조회요청
      - ka20005 : 업종일봉조회요청
      - ...
    """
    if token is None:
        token = get_access_token()

    url = f"{BASE_URL}/api/dostk/chart"

    headers: Dict[str, str] = {
        # ★ 여기 authorization 헤더가 없으면 1516 오류(토큰 미지정) 발생
        "authorization": f"Bearer {token}",
        "api-id": api_id,
        "content-type": "application/json;charset=UTF-8",
    }
    if cont_yn:
        headers["cont-yn"] = cont_yn
    if next_key:
        headers["next-key"] = next_key

    if DEBUG:  # [CHANGE]
        print("=== Kiwoom REST 요청 ===")
        print("URL:", url)
        print("api-id:", api_id)
        print("Headers(without token):", {k: v for k, v in headers.items() if k != "authorization"})
        print("Body:", json.dumps(body, ensure_ascii=False))

    resp = requests.post(url, headers=headers, json=body, timeout=timeout)
    status = resp.status_code

    try:
        data = resp.json()
    except Exception:
        raise RuntimeError(
            f"REST 응답 JSON 파싱 실패 (status={status}, body={resp.text!r})"
        )

    print("=== Kiwoom REST 응답 ===")
    print("Status:", status)
    print("Body(JSON):", json.dumps(data, indent=2, ensure_ascii=False))

    # HTTP 에러
    if not (200 <= status < 300):
        raise RuntimeError(f"HTTP 에러: status={status}, body={resp.text!r}")

    # 키움 에러코드(차트 계열은 rt_cd / msg1 쓰는 경우가 많음)
    rt_cd = data.get("rt_cd")
    if rt_cd is not None and rt_cd != "0":
        raise RuntimeError(
            f"Kiwoom 에러: rt_cd={rt_cd}, msg={data.get('msg1')}"
        )

    # 일부 REST는 return_code / return_msg 사용
    if data.get("return_code") not in (None, 0, "0"):
        raise RuntimeError(
            f"Kiwoom 에러: return_code={data.get('return_code')}, "
            f"return_msg={data.get('return_msg')}"
        )

    return data


def call_chart_api(
    api_id: str,
    body: Dict[str, Any],
    *,
    token: Optional[str] = None,
    cont_yn: str = "N",
    next_key: str = "",
    timeout: int = 10,
) -> Dict[str, Any]:
    """
    차트 공통 엔드포인트(/api/dostk/chart)를 호출하는 헬퍼.

    사용 예시 (종목별투자자기관별차트요청: ka10060):

        from kiwoom_rest_client import call_chart_api
        body = {
            "dt": "20251201",      # 일자 (YYYYMMDD)
            "stk_cd": "005930",    # 종목코드
            "amt_qty_tp": "1",     # 1:금액, 2:수량
            "trde_tp": "0",        # 0:순매수, 1:매수, 2:매도
            "unit_tp": "1000",     # 단위 (1000:천주, 1:단주)
        }
        data = call_chart_api("ka10060", body)
    """
    return _request_kiwoom_chart(
        api_id=api_id,
        body=body,
        token=token,
        cont_yn=cont_yn,
        next_key=next_key,
        timeout=timeout,
    )


# =========================================================
# 3) 업종별 투자자 수급 래퍼 (ka10051, /api/dostk/sect)
# =========================================================

def get_sector_investor_chart(  # [CHANGE] 업종별 투자자 전용으로 재정의
    base_dt_yyyymmdd: str,
    *,
    mrkt_tp: str = "0",
    amt_qty_tp: str = "0",
    stex_tp: str = "3",
    token: Optional[str] = None,
    cont_yn: str = "N",
    next_key: str = "",
    timeout: int = 10,
) -> Dict[str, Any]:
    """
    업종별투자자순매수요청 (ka10051)

    Request 예시:
        {
            "mrkt_tp"   : "0",
            "amt_qty_tp": "0",
            "base_dt"   : "20241107",
            "stex_tp"   : "3"
        }

    Response 예시:
        {
          "inds_netprps": [
            {
              "inds_cd":"001_AL",
              "inds_nm":"종합(KOSPI)",
              "frgnr_netprps":"-622",
              "orgn_netprps":"+601",
              "ind_netprps":"-0",
              "etc_corp_netprps":"+0",
              ...
            },
            ...
          ],
          "return_code":0,
          "return_msg":"정상적으로 처리되었습니다"
        }
    """
    if token is None:
        token = get_access_token()

    url = f"{BASE_URL}/api/dostk/sect"

    headers: Dict[str, str] = {
        "authorization": f"Bearer {token}",
        "api-id": "ka10051",
        "Content-Type": "application/json;charset=UTF-8",
        "cont-yn": cont_yn,
        "next-key": next_key,
    }

    body = {
        "mrkt_tp": mrkt_tp,
        "amt_qty_tp": amt_qty_tp,
        "base_dt": base_dt_yyyymmdd,
        "stex_tp": stex_tp,
    }

    print("=== Kiwoom REST 요청 ===")
    print("URL:", url)
    print("api-id:", headers["api-id"])
    print(
        "Headers(without token):",
        {
            "api-id": headers["api-id"],
            "Content-Type": headers["Content-Type"],
            "cont-yn": headers.get("cont-yn", ""),
            "next-key": headers.get("next-key", ""),
        },
    )
    print("Body:", json.dumps(body, ensure_ascii=False))

    resp = requests.post(url, headers=headers, json=body, timeout=timeout)
    status = resp.status_code

    try:
        data = resp.json()
    except Exception:
        raise RuntimeError(
            f"REST 응답 JSON 파싱 실패 (status={status}, body={resp.text!r})"
        )
    if DEBUG:  # [CHANGE]
        print("=== Kiwoom REST 응답 ===")
        print("Status:", status)
        print("Body(JSON):", json.dumps(data, indent=2, ensure_ascii=False))

    # HTTP 에러
    if not (200 <= status < 300):
        raise RuntimeError(f"HTTP 에러: status={status}, body={resp.text!r}")

    # ka10051은 return_code / return_msg 사용
    if data.get("return_code") not in (0, "0"):
        raise RuntimeError(
            f"Kiwoom 에러: return_code={data.get('return_code')}, "
            f"return_msg={data.get('return_msg')}"
        )

    return data


# =========================================================
# 4) 단독 실행 테스트용
# =========================================================

if __name__ == "__main__":
    # 1) 토큰 발급 테스트
    try:
        token = get_access_token()
        print("[TEST] 토큰 발급 성공:", (token[:20] + "...") if token else "None")
    except Exception as e:
        print("[TEST] 토큰 발급 실패:", e)
        raise SystemExit(1)

    # 2) (선택) ka10051 업종별 투자자 수급 테스트
    #    - base_dt는 실제 거래일(YYYYMMDD)로 바꿔서 테스트
    #
    # try:
    #     data = get_sector_investor_chart(
    #         base_dt_yyyymmdd="20241107",
    #         mrkt_tp="0",
    #         amt_qty_tp="0",
    #         stex_tp="3",
    #         token=token,
    #     )
    #     print("[TEST] ka10051 호출 성공, keys:", list(data.keys()))
    # except Exception as e:
    #     print("[TEST] ka10051 호출 실패:", e)
