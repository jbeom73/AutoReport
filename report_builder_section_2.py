# report_builder_section_2.py
from __future__ import annotations

from typing import Any


def build_section2_html(issues_text: str) -> str:
    """
    2. 데일리 증시 이슈 섹션 HTML 생성
    """
    import html
    import re

    raw = (issues_text or "").strip()
    if not raw:
        # 아무 내용 없으면 기본 문구만 보여줌
        return (
            '<section class="mr-daily-wrap section2">\n'
            '  <h2 class="mr-h2">2. 데일리 증시 이슈</h2>\n'
            '  <div class="mr-daily-issues">\n'
            '    <p class="mr-issues-empty">'
            '오늘은 별도로 짚어볼 만한 주요 이슈가 정리되어 있지 않습니다.'
            '</p>\n'
            '  </div>\n'
            '</section>'
        )

    lines = [ln.rstrip("\n") for ln in raw.splitlines()]

    issues = []
    i = 0
    n = len(lines)

    while i < n:
        line = lines[i].strip()

        # 빈 줄 → 스킵
        if not line:
            i += 1
            continue

        # 파일 맨 위의 "2. 데일리 증시 이슈" 같은 섹션 제목은 무시
        if line.startswith("2.") and "데일리" in line and "이슈" in line:
            i += 1
            continue

        # 이슈 제목 라인: "*   **제목:**" 형식
        if line.startswith("*"):
            # 앞의 "*" 제거
            inner = line.lstrip("*").strip()

            # "**제목:**" 에서 제목만 추출
            m = re.match(r"\*\*(.+?)\*\*[:]?\s*$", inner)
            if m:
                title_raw = m.group(1).strip()
            else:
                # 포맷이 조금 달라도 최대한 정리
                title_raw = inner.strip("* ").rstrip(":").strip()

            title_html = html.escape(title_raw)

            # 본문 줄 모으기: 다음 bullet(*) 나오기 전까지
            body_lines = []
            i += 1
            while i < n:
                body_line = lines[i]
                stripped = body_line.strip()

                # 다음 이슈 시작이면 break
                if stripped.startswith("*"):
                    break

                if stripped:
                    body_lines.append(stripped)

                i += 1

            if body_lines:
                body_html = "<br>".join(html.escape(bl) for bl in body_lines)
            else:
                body_html = ""

            issues.append((title_html, body_html))
            continue

        i += 1

    parts: list[str] = []
    parts.append('<section class="mr-daily-wrap section2">')
    parts.append('  <h2 class="mr-h2">2. 데일리 증시 이슈</h2>')
    parts.append('  <div class="mr-daily-issues">')

    if issues:
        for idx, (title_html, body_html) in enumerate(issues, start=1):
            parts.append('    <article class="mr-issue">')
            parts.append(
                '      <h3 class="mr-issue-title">'
                f'<span class="mr-issue-badge">이슈 {idx}</span>{title_html}'
                '</h3>'
            )
            if body_html:
                parts.append(f'      <p class="mr-issue-body">{body_html}</p>')
            parts.append('    </article>')
    else:
        parts.append(
            '    <p class="mr-issues-empty">'
            '오늘은 별도로 짚어볼 만한 주요 이슈가 정리되어 있지 않습니다.'
            '</p>'
        )

    parts.append('  </div>')
    parts.append('</section>')

    return "\n".join(parts)
