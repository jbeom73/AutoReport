D:\python\AutoReport\
  config.py              # 경로, 날짜 유틸
  utils.py               # 공용 포맷터
  market_data.py         # pykrx 데이터 수집 + 스냅샷 저장/로드
  sector_filter.py       # 업종 필터링/요약
  summary_gen.py         # Gemini 요약 + RSS
  top_netbuy.py          # 외국인/기관 순매수 상위 10선
  report_builder.py      # txt/HTML 리포트 조립
  wp_client.py           # 워드프레스 API 클라이언트
  run_daily_market_report.py   # pykrx + Gemini 돌려서 스냅샷/텍스트 리포트 생성
  publish_daily_report_wp.py   # 최신 스냅샷/요약 기반으로 WP에 글 업로드
  secret_config.py       # (이미 있음) GEMINI_API_KEY, WP_URL, WP_USER, WP_APP_PASS
