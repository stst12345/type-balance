# 현실 밸런스 테스트 (`type.1yeol.com`)

한국 직장인·소비·돈 관리·연애 현실 밸런스 10문항 성향 테스트 + 실시간 익명 통계.
쓰레드 `@o_fast82`에서 1.2만 뷰를 넘긴 "남은 연차 5일, 수당 vs 휴가" 같은 현실 밸런스 질문을
1문항씩 원터치로 고르면 8가지 현실 캐릭터 유형과 문항별 실시간 선택 비율을 보여줍니다.

- 라이브: https://type.1yeol.com
- 저장소: https://github.com/stst12345/type-balance
- 스택: 정적 HTML/CSS/JS + Cloudflare Pages Functions(`/api/*`) + Cloudflare D1(무료 한도)
- 게시자: `ca-pub-3132562341790872` · 전용 광고 슬롯 3개(상단 디스플레이 / 중간 인아티클 / 하단 멀티플렉스)

## 기능

1. **10문항 현실 밸런스 테스트** — A/B 선택지 원터치, 문항마다 실시간 전체 선택 비율(%) 공개
2. **3개 밸런스 축 → 8가지 현실 캐릭터** — 소비(안전빵 S ↔ 플렉스 F) · 시간·일(효율 E ↔ 낭만 N) · 관계(현실 R ↔ 마음 M)
3. **결과 성향 카드** — `<canvas>` 1080×1350 PNG 저장, 결과 링크 복사(`/t/{유형코드}`), 공유 모드(`/?r=코드`)
4. **익명 실시간 통계** — Cloudflare D1(`type-balance-db`)에 문항별 선택 수·유형 분포만 저장, 장애 시 기본 통계(`data/site_data.json`의 `defaultStats`)로 폴백
5. **1yeol.com 연관 서비스** — `pick.1yeol.com`, `salary.1yeol.com`, `tax.1yeol.com` 하단 추천 버튼
6. **법적·SEO** — `privacy.html`, `robots.txt`, `sitemap.xml`, `og-image.png`, 시맨틱 HTML5, JSON-LD(WebSite·FAQPage), 유형별 정적 페이지 `/t/{CODE}` 8개

## 구조

```
data/site_data.json          # 단일 원본: 문항·축·유형 8종·기본 통계·연관 서비스·애드센스 슬롯
tools/build_static.py        # data.js, /t/*.html 8개, sitemap.xml, seed.sql 생성
tools/make_og.py             # og-image.png 생성
public/                      # Cloudflare Pages 출력 디렉터리 (index.html, app.js, style.css, t/*.html ...)
functions/api/[[path]].js    # Pages Functions API: /api/health · /api/config · /api/stats · /api/submit
local_server.py              # 로컬 SQLite D1 에뮬레이션 + 동일 API 계약 서버
schema.sql / seed.sql        # D1 스키마 · 기본 통계 시드
tests/                       # test_scoring.py · test_functions_js.py · test_api.py · test_ui.py
```

## 점수 규칙

- 문항 1~4: 소비 축(S 안전빵 / F 플렉스), 문항 5~7: 시간·일 축(E 효율 / N 낭만), 문항 8~10: 관계 축(R 현실 / M 마음)
- 각 축의 다수 선택이 극이 되고, `소비+시간+관계` 3글자 코드가 유형이 된다(예: `SER` 갓생 안전빵 전략가, `FER` 연차까지 돈으로 바꾸는 효율충, `FNR` 일단 지르고 보는 플렉스형)
- 소비 축은 4문항이라 2-2 동점이 가능 → **동점이면 1번 문항(월급날)의 선택을 따른다** (JS·Python 동일 구현, 전수 1,024조합 패리티 검사)

## API

| 메서드 | 경로 | 응답 |
|---|---|---|
| GET | `/api/health` | `{ok:true, db:"ok"|"error", runtime}` |
| GET | `/api/config` | `{ok:true, siteUrl, adsense:{enabled, client, slots:{top,mid,bottom}}, turnstileEnabled:false}` |
| GET | `/api/stats` | `{ok:true, stats:{total, questions:[{q,a,b,pctA,pctB}×10], types:{8}, typesTotal}}` · DB 장애 시 `503 {ok:false, error:"stats_unavailable"}` |
| POST | `/api/submit` | body `{answers:["a"|"b" ×10]}` → `{ok:true, type, stats, rank:{count, pct}}` · `400 invalid_answers` · `429 rate_limited`(IP 해시당 10분 30건) · `500 db_error` |

## 로컬 실행 · 테스트

```bash
python3 tools/build_static.py      # 정적 산출물 재생성
python3 local_server.py --port 8790 --fresh
python3 tests/test_scoring.py      # 데이터·점수계산·통계 빌더 (309)
python3 tests/test_functions_js.py # Functions/프론트 JS 패리티·정적 검사 (QuickJS, 160)
python3 tests/test_api.py          # 로컬 API 왕복 (137)
LD_LIBRARY_PATH=/workspace/.libs/usr/lib/x86_64-linux-gnu python3 tests/test_ui.py   # Playwright UI (139)
# 합계 745건 PASS
```

## 배포 (표준 파이프라인)

GitHub `stst12345/type-balance` → Cloudflare Pages `type-balance` (출력 `public`, 빌드 명령 없음, D1 바인딩 `DB`) → `type.1yeol.com` 커스텀 도메인 → 애드센스 3슬롯.
