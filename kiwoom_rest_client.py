# kiwoom_rest_client.py
import os
import json
import requests
from dotenv import load_dotenv

BASE_URL = "https://api.kiwoom.com"      # 실전투자
# BASE_URL = "https://mockapi.kiwoom.com"  # 모의투자면 이걸로

# secret_config 우선 사용
try:
    from secret_config import KIWOOM_APP_KEY, KIWOOM_SECRET_KEY
except ImportError:
    KIWOOM_APP_KEY = None
    KIWOOM_SECRET_KEY = None


def get_access_token() -> str:
    """
    키움 REST 접근토큰 발급
    - 1순위: secret_config.KIWOOM_APP_KEY / KIWOOM_SECRET_KEY
    - 2순위: 환경변수 KIWOOM_APP_KEY / KIWOOM_SECRET_KEY (.env)
    반환값: '순수 토큰 문자열' (Bearer 안 붙임)
    """
    load_dotenv()

    appkey = KIWOOM_APP_KEY or os.getenv("KIWOOM_APP_KEY")
    secretkey = KIWOOM_SECRET_KEY or os.getenv("KIWOOM_SECRET_KEY")

    if not appkey or not secretkey:
        raise RuntimeError(
            "키움 키가 없습니다.\n"
            "- secret_config.py에 KIWOOM_APP_KEY / KIWOOM_SECRET_KEY 상수로 넣거나\n"
            "- 환경변수(KIWOOM_APP_KEY / KIWOOM_SECRET_KEY)로 설정하세요."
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

    resp = requests.post(url, headers=headers, json=body)

    print("=== 토큰 발급 응답 ===")
    print("Status:", resp.status_code)
    try:
        data = resp.json()
        print("Body(JSON):", json.dumps(data, indent=2, ensure_ascii=False))
    except Exception:
        print("Body(TEXT):", resp.text)
        resp.raise_for_status()
        raise

    if resp.status_code != 200:
        raise RuntimeError(f"토큰 발급 실패 (HTTP {resp.status_code})")

    # access_token / token 둘 중 뭐가 오든 대응
    token = data.get("access_token") or data.get("token")
    if not token:
        raise RuntimeError(
            "토큰 응답에 access_token/token 키가 없습니다.\n"
            f"return_code={data.get('return_code')}, return_msg={data.get('return_msg')}"
        )

    # 여기서는 'Bearer ' 안 붙이고 순수 토큰만 리턴
    return token


if __name__ == "__main__":
    t = get_access_token()
    print("최종 토큰:", t)
