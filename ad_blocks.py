# ad_blocks.py
from __future__ import annotations


def build_ad_block() -> str:
    """본문 중간(in-article) 광고 블럭 하나 리턴."""
    return """
<div class="mr-ad-wrap">
  <ins class="adsbygoogle"
       style="display:block; text-align:center;"
       data-ad-layout="in-article"
       data-ad-format="fluid"
       data-ad-client="ca-pub-4436194007293512"
       data-ad-slot="3922764600"></ins>
</div>
    """.strip()
