# wp_client.py
from __future__ import annotations

from typing import Dict, Any, Optional, Literal
from pathlib import Path
import mimetypes

import requests

from secret_config import WP_URL, WP_USER, WP_APP_PASS


# -------------------------------
# 공통 엔드포인트 헬퍼
# -------------------------------
def _posts_endpoint() -> str:
    return WP_URL.rstrip("/") + "/wp-json/wp/v2/posts"


def _pages_endpoint() -> str:
    return WP_URL.rstrip("/") + "/wp-json/wp/v2/pages"


def _media_endpoint() -> str:
    return WP_URL.rstrip("/") + "/wp-json/wp/v2/media"


# -------------------------------
# 슬러그로 기존 글/페이지 조회
# -------------------------------
def get_post_by_slug(
    slug: str,
    post_type: Literal["post", "page"] = "post",
) -> Optional[Dict[str, Any]]:
    """
    슬러그로 기존 포스트/페이지 1개 조회.
    없으면 None 반환.
    """
    if post_type == "page":
        api_url = _pages_endpoint()
    else:
        api_url = _posts_endpoint()

    params = {
        "slug": slug,
        "per_page": 1,
    }
    resp = requests.get(api_url, params=params, auth=(WP_USER, WP_APP_PASS))

    if resp.status_code >= 400:
        print("❌ WordPress 슬러그 조회 실패")
        print("❌ 응답 코드:", resp.status_code)
        print("❌ 응답 바디:", resp.text)
        return None

    try:
        data = resp.json()
    except Exception as e:
        print("❌ 슬러그 조회 JSON 파싱 실패:", e)
        return None

    if isinstance(data, list) and data:
        return data[0]

    return None


# -------------------------------
# 포스트/페이지 생성 / 덮어쓰기
# -------------------------------
def post_to_wordpress(
    title: str,
    content: str,
    slug: str | None = None,
    status: str = "draft",
    overwrite: bool = False,
    post_type: Literal["post", "page"] = "post",
) -> Dict[str, Any]:
    """
    워드프레스 포스트/페이지 생성/업데이트

    - slug 가 없거나 overwrite=False 이면: 무조건 새 글/페이지 생성
    - slug 있고 overwrite=True 이면:
        1) 해당 slug 글/페이지 존재 → /posts/{id} 또는 /pages/{id} 로 업데이트
        2) 없으면 → 새 글/페이지 생성

    post_type:
      - "post" → 글
      - "page" → 페이지
    """
    data: Dict[str, Any] = {
        "title": title,
        "content": content,
        "status": status,
    }
    if slug:
        data["slug"] = slug

    # 기본값: 새 글/페이지 생성
    if post_type == "page":
        base_endpoint = _pages_endpoint()
    else:
        base_endpoint = _posts_endpoint()

    api_url = base_endpoint
    mode = "create"

    # 덮어쓰기 모드인 경우
    if slug and overwrite:
        existing_post = get_post_by_slug(slug, post_type=post_type)
        if existing_post:
            post_id = existing_post.get("id")
            if post_id:
                api_url = f"{base_endpoint}/{post_id}"
                mode = "update"

    resp = requests.post(api_url, json=data, auth=(WP_USER, WP_APP_PASS))
    if resp.status_code >= 400:
        print(f"❌ WordPress {post_type} {mode} 실패")
        print("❌ WordPress 응답 코드:", resp.status_code)
        print("❌ WordPress 응답 바디:", resp.text)
        resp.raise_for_status()

    j = resp.json()
    print(f"✅ Posted ({mode}, {post_type}): {j.get('link')}")
    return j


# -------------------------------
# 미디어 업로드
# -------------------------------
def upload_media(
    path: str,
    title: Optional[str] = None,
    alt_text: Optional[str] = None,
) -> str:
    """
    로컬 파일을 워드프레스 미디어로 업로드하고,
    업로드된 파일의 최종 URL(source_url)을 반환.

    - WP REST 권장 방식: 바이너리 스트림 + Content-Type 헤더 사용
    """
    file_path = Path(path)
    if not file_path.exists():
        raise FileNotFoundError(f"파일이 존재하지 않습니다: {file_path}")

    media_url = _media_endpoint()

    filename = file_path.name
    # 파일 확장자로 MIME 타입 추정
    mime_type, _ = mimetypes.guess_type(filename)
    if mime_type is None:
        # png 기본값
        mime_type = "image/png"

    headers = {
        "Content-Disposition": f'attachment; filename="{filename}"',
        "Content-Type": mime_type,
    }

    print(f"[DEBUG] Upload media → {media_url}")
    print(f"[DEBUG]   filename={filename}, mime_type={mime_type}")

    # 1) 파일 바이너리 업로드
    with file_path.open("rb") as f:
        resp = requests.post(
            media_url,
            headers=headers,
            data=f,  # 바이너리 스트림 그대로 전송
            auth=(WP_USER, WP_APP_PASS),
        )

    if resp.status_code >= 400:
        print("❌ WordPress 미디어 업로드 실패")
        print("❌ 응답 코드:", resp.status_code)
        print("❌ 응답 바디:", resp.text)
        resp.raise_for_status()

    # 2) JSON 파싱 (여기서 가끔 HTML이 오는 경우 방어)
    try:
        media_json = resp.json()
    except ValueError:
        # 워드프레스가 JSON이 아닌 걸 돌려줬을 때 (HTML 에러 페이지 등)
        print("[ERROR] WordPress media upload JSON decode 실패")
        print("  status:", resp.status_code)
        print("  content-type:", resp.headers.get("Content-Type"))
        print("  body preview:")
        print(resp.text[:1000])  # 앞부분 1000자만 찍기
        raise RuntimeError(
            f"WordPress media upload 실패 (status={resp.status_code})"
        )

    media_id = media_json.get("id")
    source_url = media_json.get("source_url")

    print(f"✅ 미디어 업로드 성공: id={media_id}, url={source_url}")

    # 3) title / alt_text 있으면 메타데이터 업데이트
    if (title or alt_text) and media_id:
        meta: Dict[str, Any] = {}
        if title:
            meta["title"] = title
        if alt_text:
            meta["alt_text"] = alt_text

        meta_url = f"{media_url}/{media_id}"
        print(f"[DEBUG] 미디어 메타데이터 업데이트 → {meta_url} ({meta})")
        resp2 = requests.post(
            meta_url,
            json=meta,
            auth=(WP_USER, WP_APP_PASS),
        )
        if resp2.status_code >= 400:
            print("⚠️ 미디어 메타데이터 업데이트 실패 (무시 가능)")
            print("⚠️ 응답 코드:", resp2.status_code)
            print("⚠️ 응답 바디:", resp2.text)
        else:
            media_json2 = resp2.json()
            source_url = media_json2.get("source_url", source_url)

    if not source_url:
        raise RuntimeError("업로드는 성공했지만 source_url을 찾지 못했습니다.")

    return source_url
