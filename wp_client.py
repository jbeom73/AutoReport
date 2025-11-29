# wp_client.py
from __future__ import annotations

from typing import Dict, Any

import requests

from secret_config import WP_URL, WP_USER, WP_APP_PASS


def post_to_wordpress(
    title: str,
    content: str,
    slug: str | None = None,
    status: str = "draft",
) -> Dict[str, Any]:
    """
    워드프레스 포스트 생성
    """
    api_url = WP_URL.rstrip("/") + "/wp-json/wp/v2/posts"

    data: Dict[str, Any] = {
        "title": title,
        "content": content,
        "status": status,
    }
    if slug:
        data["slug"] = slug

    resp = requests.post(api_url, json=data, auth=(WP_USER, WP_APP_PASS))
    if resp.status_code >= 400:
        print("❌ WordPress 응답 코드:", resp.status_code)
        print("❌ WordPress 응답 바디:", resp.text)
        resp.raise_for_status()

    j = resp.json()
    print(f"✅ Posted: {j.get('link')}")
    return j
