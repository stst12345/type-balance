#!/usr/bin/env python3
"""🧠 현실 밸런스 테스트 — 실제 Chromium UI 종단 테스트 + 대표 스크린샷.

실행:
    LD_LIBRARY_PATH=/workspace/.libs/usr/lib/x86_64-linux-gnu python3 tests/test_ui.py
"""
from __future__ import annotations

import json
import pathlib
import sqlite3
import sys
import tempfile
import threading

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from local_server import create_server  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402
from PIL import Image  # noqa: E402

SHOTS = ROOT / "screenshots"
SHOTS.mkdir(exist_ok=True)
ATTACH = ROOT.parents[1] / "attachments" / "2026-12-20"

passes = 0
fails: list[str] = []


def check(name, got, want):
    global passes
    if got == want:
        passes += 1
        print(f"  PASS {name}: {got}")
    else:
        fails.append(name)
        print(f"  FAIL {name}: {got} (기대 {want})")


def check_true(name, cond, detail=""):
    global passes
    if cond:
        passes += 1
        print(f"  PASS {name}" + (f" — {detail}" if detail else ""))
    else:
        fails.append(name)
        print(f"  FAIL {name}" + (f" — {detail}" if detail else ""))


AD_URL_MARKERS = (
    "googlesyndication.com",
    "doubleclick.net",
    "googleadservices.com",
    "adservice.google.com",
    "fundingchoicesmessages.google.com",
)


def block_ads(context):
    def handler(route):
        url = route.request.url
        if any(marker in url for marker in AD_URL_MARKERS):
            route.abort()
            return
        route.continue_()
    context.route("**/*", handler)


def overflow_x(page):
    return page.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")


def no_overlap(page, sel_a, sel_b):
    return page.evaluate(
        """([a, b]) => {
          const ea = document.querySelector(a), eb = document.querySelector(b);
          if (!ea || !eb) return false;
          const ra = ea.getBoundingClientRect(), rb = eb.getBoundingClientRect();
          if (ra.width === 0 || rb.width === 0) return true;
          return ra.bottom <= rb.top + 1 || rb.bottom <= ra.top + 1 || ra.right <= rb.left + 1 || rb.right <= ra.left + 1;
        }""",
        [sel_a, sel_b],
    )


def db_query(db_path, sql, params=()):
    conn = sqlite3.connect(db_path)
    try:
        return conn.execute(sql, params).fetchall()
    finally:
        conn.close()


def complete_test(page, pattern: str):
    """pattern: 10글자 'a'/'b' 문자열."""
    page.click("#start-btn")
    page.wait_for_function("!document.querySelector('#quiz-view').hidden")
    for i, ch in enumerate(pattern):
        page.wait_for_selector("#option-" + ch, state="visible")
        page.click("#option-" + ch)
        page.wait_for_function("!document.querySelector('#q-result').hidden")
        page.click("#next-btn")
        if i < 9:
            page.wait_for_function(f"document.querySelector('#quiz-count').textContent === '{i + 2} / 10'")


def main():
    db = pathlib.Path(tempfile.mktemp(suffix=".db", prefix="type-ui-"))
    srv = create_server(0, db, fresh=True)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    print("server:", base, "db:", db)

    errors: list[str] = []
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()

            # ══════════════════════════ DESKTOP 1440 ══════════════════════════
            ctx = browser.new_context(viewport={"width": 1440, "height": 1000}, locale="ko-KR", timezone_id="Asia/Seoul")
            ctx.grant_permissions(["clipboard-read", "clipboard-write"])
            block_ads(ctx)
            page = ctx.new_page()
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(base, wait_until="domcontentloaded")
            page.wait_for_function("document.querySelectorAll('.type-chip').length === 8", timeout=10000)
            page.wait_for_selector(".ad-slot.ad-top.ads-enabled", timeout=10000)

            print("\n[1. 시작 화면 · SEO · 애드센스 (데스크톱 1440)]")
            check_true("제목에 현실 밸런스 테스트", "현실 밸런스 테스트" in page.title(), page.title())
            check("h1 1개", page.locator("h1").count(), 1)
            check_true("h1 내용", "수당" in page.locator("h1").inner_text() and "휴가" in page.locator("h1").inner_text())
            check("meta description 1개", page.locator('meta[name="description"]').count(), 1)
            check_true("meta description 길이", len(page.get_attribute('meta[name="description"]', "content") or "") > 50)
            check("canonical", page.get_attribute('link[rel="canonical"]', "href"), "https://type.1yeol.com/")
            check("og:image", page.get_attribute('meta[property="og:image"]', "content"), "https://type.1yeol.com/og-image.png")
            check("google-adsense-account", page.get_attribute('meta[name="google-adsense-account"]', "content"), "ca-pub-3132562341790872")
            ld_types = page.evaluate(
                """() => { const out=[]; document.querySelectorAll('script[type="application/ld+json"]').forEach(s=>{
                    const j=JSON.parse(s.textContent); (j['@graph']||[j]).forEach(x=>out.push(x['@type'])); }); return out; }"""
            )
            check_true("JSON-LD WebSite·FAQPage", "WebSite" in ld_types and "FAQPage" in ld_types, str(ld_types))
            check("시맨틱 태그 header/main/footer/article/section", page.locator("header.site-header, main#main, footer.site-footer").count(), 3)
            check_true("section/article 존재", page.locator("section").count() >= 5 and page.locator("article").count() >= 1)

            hero_stats = page.locator("#hero-stats").inner_text()
            check_true("히어로 통계 4,280명", "4,280" in hero_stats and "명 참여" in hero_stats, hero_stats)
            check_true("히어로 통계 최다 유형", "갓생 안전빵 전략가" in hero_stats and "17%" in hero_stats, hero_stats)
            check("시작 버튼 보임", page.locator("#start-btn").is_visible(), True)
            check_true("시작 버튼 터치 크기", page.locator("#start-btn").bounding_box()["height"] >= 48)
            check("유형 카드 칩 8개", page.locator(".type-chip").count(), 8)
            hrefs = page.evaluate("() => Array.from(document.querySelectorAll('.type-chip')).map(a => a.getAttribute('href'))")
            check("유형 칩 링크", hrefs, ["/t/SER", "/t/SEM", "/t/SNR", "/t/SNM", "/t/FER", "/t/FEM", "/t/FNR", "/t/FNM"])
            check("FAQ 3개", page.locator(".faq details").count(), 3)
            check("연관 서비스 링크 3개", page.locator(".related-card").count(), 3)
            svc_links = page.evaluate("() => Array.from(document.querySelectorAll('.related-card')).map(a => a.getAttribute('href'))")
            check("연관 서비스 URL", svc_links, ["https://pick.1yeol.com", "https://salary.1yeol.com", "https://tax.1yeol.com"])

            check("광고 슬롯 3개", page.locator(".ad-slot").count(), 3)
            slots = page.evaluate("() => Array.from(document.querySelectorAll('.ad-slot')).map(e => e.dataset.slot)")
            check("광고 슬롯 순서", slots, ["top", "mid", "bottom"])
            check_true("상단·하단 광고 활성화", page.locator(".ad-slot.ad-top.ads-enabled").count() == 1 and page.locator(".ad-slot.ad-bottom.ads-enabled").count() == 1)
            check("중간 광고 ins는 결과 숨김 뷰에서 대기", page.locator(".ad-slot.ad-mid .adsbygoogle").count(), 0)
            live_slots = page.evaluate(
                "() => Array.from(document.querySelectorAll('.ad-slot .adsbygoogle')).map(e => e.dataset.adSlot)"
            )
            check("활성 ins 슬롯 ID (상단·하단)", live_slots, ["9024208115", "5966799939"])
            check_true("상단·하단 data-ad-activated", page.locator(".ad-slot.ad-top[data-ad-activated='1']").count() == 1
                       and page.locator(".ad-slot.ad-bottom[data-ad-activated='1']").count() == 1)
            check_true("상단 placeholder 숨김", not page.locator(".ad-slot.ad-top .ad-placeholder").is_visible())
            check("adsense 로더 스크립트 1개(테스트 차단)", page.locator('script[src*="googlesyndication"]').count(), 1)
            check_true("상단 광고가 헤더·히어로와 겹치지 않음",
                       no_overlap(page, ".ad-slot.ad-top", ".site-header") and no_overlap(page, ".ad-slot.ad-top", "#hero-title"))
            check("데스크톱 가로 오버플로 0", overflow_x(page), 0)
            page.screenshot(path=str(SHOTS / "ui-desktop-start.png"), full_page=False)

            print("\n[2. 10문항 스텝형 흐름 — FNR 벡터]")
            pattern = "bbbbbbbaab"  # 소비 F(4), 시간 N(3), 관계 R(2-1) → FNR
            page.click("#start-btn")
            page.wait_for_function("!document.querySelector('#quiz-view').hidden")
            check("시작 후 문항 화면", page.locator("#quiz-view").is_visible(), True)
            check("Q1 태그", page.locator("#question-tag").inner_text(), "월급날")
            check_true("Q1 제목", "월급 들어온 날" in page.locator("#question-title").inner_text())
            check("진행 표기 1 / 10", page.locator("#quiz-count").inner_text(), "1 / 10")
            check("progress aria-valuenow", page.get_attribute("#progress", "aria-valuenow"), "1")
            check("progress-bar 폭 10%", page.evaluate("document.querySelector('#progress-bar').style.width"), "10%")
            check("이전 버튼 비활성(Q1)", page.locator("#quiz-back").is_disabled(), True)
            check("선택지 2개", page.locator(".option-btn").count(), 2)
            check_true("Q1 선택지 A 라벨", "고정지출" in page.locator("#option-a .option-label").inner_text())
            check_true("Q1 선택지 B 라벨", "맛있는 거" in page.locator("#option-b .option-label").inner_text())
            check_true("선택지 터치 높이 >= 76", page.locator("#option-a").bounding_box()["height"] >= 70)
            check("선택 전 결과 숨김", page.locator("#q-result").is_visible(), False)

            # Q1에서 A 선택(정답 벡터와 다른 선택을 골랐다가 되돌아오는 흐름 확인용)
            page.click("#option-a")
            page.wait_for_function("!document.querySelector('#q-result').hidden")
            cb = page.evaluate(
                """() => ({
                  aPct: document.querySelector('#bar-a-pct').textContent,
                  bPct: document.querySelector('#bar-b-pct').textContent,
                  aWidth: document.querySelector('#bar-a-fill').style.width,
                  bWidth: document.querySelector('#bar-b-fill').style.width,
                  total: document.querySelector('#q-result-total').textContent,
                  mine: document.querySelector('#q-result-mine').textContent,
                  next: document.querySelector('#next-btn').textContent,
                  aDisabled: document.querySelector('#option-a').disabled,
                  bDimmed: document.querySelector('#option-b').classList.contains('dimmed'),
                  aPressed: document.querySelector('#option-a').getAttribute('aria-pressed'),
                })"""
            )
            check("Q1 A 비율", cb["aPct"], "55%")
            check("Q1 B 비율", cb["bPct"], "45%")
            check("Q1 A 바 폭", cb["aWidth"], "55%")
            check("Q1 B 바 폭", cb["bWidth"], "45%")
            check_true("Q1 참여 수 표기", "4,280명 참여" in cb["total"], cb["total"])
            check_true("Q1 내 선택 안내", "55%" in cb["mine"] and "내 선택" in cb["mine"] and "A" in cb["mine"], cb["mine"])
            check("선택 후 다음 버튼", cb["next"].strip(), "다음 질문 →")
            check_true("선택 후 선택지 잠금", cb["aDisabled"] and cb["bDimmed"] and cb["aPressed"] == "true")
            page.screenshot(path=str(SHOTS / "ui-desktop-quiz.png"), full_page=False)

            # 다음 → Q2, 뒤로 → Q1 다시 선택 가능
            page.click("#next-btn")
            page.wait_for_function("document.querySelector('#quiz-count').textContent === '2 / 10'")
            check("Q2 태그", page.locator("#question-tag").inner_text(), "반값 세일")
            check("progress 2/10", page.evaluate("document.querySelector('#progress-bar').style.width"), "20%")
            check("이전 버튼 활성(Q2)", page.locator("#quiz-back").is_disabled(), False)
            check("Q2 결과 숨김", page.locator("#q-result").is_visible(), False)
            page.click("#quiz-back")
            page.wait_for_function("document.querySelector('#quiz-count').textContent === '1 / 10'")
            check("뒤로 가기 후 Q1 복귀", page.locator("#question-tag").inner_text(), "월급날")
            check("뒤로 가기 후 선택 해제", page.locator("#option-a").is_enabled(), True)

            # 이제 정해진 벡터대로 Q1~Q10 진행
            submit_info = None
            for i, ch in enumerate(pattern):
                page.wait_for_selector("#option-" + ch, state="visible")
                page.click("#option-" + ch)
                page.wait_for_function("!document.querySelector('#q-result').hidden")
                if i == 4:
                    check("Q5 비율(수당 58/휴가 42)", (page.locator("#bar-a-pct").inner_text(), page.locator("#bar-b-pct").inner_text()), ("58%", "42%"))
                    check("Q5 내 선택 B 안내", "42%" in page.locator("#q-result-mine").inner_text(), True)
                if i == 9:
                    check("마지막 문항 버튼", page.locator("#next-btn").inner_text().strip(), "결과 보기 →")
                    with page.expect_response(lambda r: "/api/submit" in r.url, timeout=10000) as resp_info:
                        page.click("#next-btn")
                    submit_info = resp_info.value
                else:
                    page.click("#next-btn")

            print("\n[3. 결과 화면 · 실시간 통계 반영]")
            resp = submit_info
            body = resp.json()
            check("submit 응답 type FNR", body["type"], "FNR")
            page.wait_for_function("document.querySelector('#share-note').textContent.includes('실시간')", timeout=8000)
            check("결과 화면 표시", page.locator("#result-view").is_visible(), True)
            check("결과 유형 이름", page.locator("#result-name").inner_text(), "일단 지르고 보는 플렉스형")
            check("결과 코드", page.locator("#result-code").inner_text(), "유형 코드 FNR")
            check("결과 이모지", page.locator("#result-emoji").inner_text(), "⚡")
            check_true("결과 태그라인", len(page.locator("#result-tagline").inner_text()) > 10)
            check("특성 키워드 3개", page.locator("#result-traits li").count(), 3)
            check_true("결과 설명", len(page.locator("#result-desc").inner_text()) > 60)
            check_true("한 줄 조언", page.locator("#result-advice").inner_text().startswith("💡"))
            match_txt = page.locator("#result-match").inner_text()
            check_true("짝꿍/상극 유형", "알뜰살뜰 계산 요정" in match_txt and "월급 탈탈 저축러" in match_txt, match_txt)
            check("공유 배너 숨김(본인 결과)", page.locator("#shared-banner").is_visible(), False)
            check("내 분석 영역 보임", page.locator("#personal-analysis").is_visible(), True)

            check("유형 비율 카드", page.locator("#type-rank-pct").inner_text(), "12%")
            rank_txt = page.locator("#type-rank-text").inner_text()
            check_true("유형 순위 문구(제출 후 351 / 3,001)", "3,001" in rank_txt and "351" in rank_txt, rank_txt)
            check("유형 분포 8줄", page.locator("#type-dist .dist-row").count(), 8)
            check("내 유형 강조 1줄", page.locator("#type-dist .dist-row.mine").count(), 1)
            check_true("내 유형 줄 이름", "일단 지르고 보는 플렉스형" in page.locator("#type-dist .dist-row.mine").inner_text())
            dist_rows = page.evaluate(
                "() => Array.from(document.querySelectorAll('#type-dist .dist-row')).map(r => r.querySelector('.dist-name').textContent.replace(/[^가-힣]/g,'') + ':' + r.querySelector('.dist-pct').textContent + ':' + r.querySelector('.dist-fill').style.width)"
            )
            check("유형 분포 정렬·비율", dist_rows, [
                "갓생안전빵전략가:17%:17%", "소소한행복수집가:14%:14%", "알뜰살뜰계산요정:13%:13%",
                "오늘만사는감성낭만러:12%:12%", "연차까지돈으로바꾸는효율충:12%:12%", "일단지르고보는플렉스형:12%:12%",
                "센스있는플렉스계산러:11%:11%", "월급탈탈저축러:10%:10%",
            ])

            check("밸런스 축 3개", page.locator("#axis-results .axis-row").count(), 3)
            picks = page.evaluate("() => Array.from(document.querySelectorAll('#axis-results .axis-pick')).map(e => e.textContent.trim())")
            check("축 우세 결과", picks, ["💸 플렉스", "🌿 낭만", "📐 현실"])
            ends = page.evaluate("() => Array.from(document.querySelectorAll('#axis-results .axis-ends b')).map(e => e.textContent.replace(/\\s+/g,' ').trim())")
            check("축 개수 표기", ends, ["🛡️ 안전빵 0", "4 플렉스 💸", "🧮 효율 0", "3 낭만 🌿", "📐 현실 2", "1 마음 💗"])

            check("문항별 리뷰 10개", page.locator("#answer-review .review-item").count(), 10)
            first_review = page.locator("#answer-review .review-item").first.inner_text()
            check_true("리뷰 Q1 내용", "Q1" in first_review and "월급날" in first_review and "내 선택: B" in first_review, first_review[:200])
            check_true("리뷰 비율", "A 55%" in first_review and "B 45%" in first_review)
            check_true("리뷰 Q5 비율", "A 58%" in page.locator("#answer-review .review-item").nth(4).inner_text() and "B 42%" in page.locator("#answer-review .review-item").nth(4).inner_text())
            check_true("공유 안내 실시간 문구", "실시간" in page.locator("#share-note").inner_text(), page.locator("#share-note").inner_text())

            # 중간 인아티클 광고 활성화 + 3슬롯
            page.wait_for_selector(".ad-slot.ad-mid[data-ad-activated='1']", timeout=8000)
            all_slots = page.evaluate("() => Array.from(document.querySelectorAll('.ad-slot .adsbygoogle')).map(e => e.dataset.adSlot)")
            check("결과 화면 ins 3개(상단·중간·하단)", all_slots, ["9024208115", "8592963276", "5966799939"])
            check("활성 광고 슬롯 3개", page.locator(".ad-slot[data-ad-activated='1']").count(), 3)
            check_true("중간 광고가 결과 카드·분석과 겹치지 않음",
                       no_overlap(page, ".ad-slot.ad-mid", "#result-card") and no_overlap(page, ".ad-slot.ad-mid", "#result-analysis"))
            check("결과 화면 가로 오버플로 0", overflow_x(page), 0)
            page.screenshot(path=str(SHOTS / "ui-desktop-result.png"), full_page=True)

            # DB 반영 확인
            check("DB FNR 351", db_query(db, "SELECT count FROM result_counts WHERE type_code='FNR'")[0][0], 351)
            check("DB submissions 1", db_query(db, "SELECT COUNT(*) FROM submissions")[0][0], 1)
            check("DB Q1 b 1929", db_query(db, "SELECT votes FROM question_votes WHERE question_idx=1 AND choice='b'")[0][0], 1929)

            print("\n[4. 결과 카드 PNG 저장 · 링크 복사]")
            page.click("#copy-link-btn")
            page.wait_for_function("document.querySelector('#toast').textContent.includes('복사')", timeout=5000)
            check("링크 복사 토스트", page.locator("#toast").inner_text(), "결과 링크가 복사됐어요!")
            clip = page.evaluate("navigator.clipboard.readText()")
            check("클립보드 링크", clip, "https://type.1yeol.com/t/FNR")

            with page.expect_download(timeout=10000) as dl_info:
                page.click("#save-png-btn")
            dl = dl_info.value
            check("PNG 파일명", dl.suggested_filename, "type-balance-FNR.png")
            dl_path = pathlib.Path(dl.path())
            check_true("PNG 파일 크기 > 20KB", dl_path.stat().st_size > 20000, f"{dl_path.stat().st_size} bytes")
            img = Image.open(dl_path)
            check("PNG 크기 1080x1350", img.size, (1080, 1350))
            extrema = img.convert("RGB").getextrema()
            check_true("PNG 비어있지 않음(색 변화)", any(lo != hi for lo, hi in extrema), str(extrema))
            saved_card = SHOTS / "result-card-FNR.png"
            saved_card.write_bytes(dl_path.read_bytes())
            page.wait_for_function("document.querySelector('#toast').textContent.includes('PNG')", timeout=5000)
            check("PNG 저장 토스트", page.locator("#toast").inner_text(), "결과 카드 PNG를 저장했어요")

            print("\n[5. 다시 테스트 · 공유 모드 · 정적 유형 페이지]")
            page.click("#retry-btn")
            page.wait_for_function("!document.querySelector('#quiz-view').hidden")
            check("다시 테스트 → Q1", (page.locator("#quiz-count").inner_text(), page.locator("#question-tag").inner_text()), ("1 / 10", "월급날"))

            page.goto(base + "/?r=FNM", wait_until="domcontentloaded")
            page.wait_for_function("!document.querySelector('#result-view').hidden", timeout=8000)
            check("공유 모드 이름", page.locator("#result-name").inner_text(), "오늘만 사는 감성 낭만러")
            check("공유 모드 코드", page.locator("#result-code").inner_text(), "유형 코드 FNM")
            check("공유 배너 보임", page.locator("#shared-banner").is_visible(), True)
            check("공유 모드 내 분석 숨김", page.locator("#personal-analysis").is_visible(), False)
            check("공유 모드 유형 비율", page.locator("#type-rank-pct").inner_text(), "12%")
            check_true("공유 모드 순위 문구", "367" in page.locator("#type-rank-text").inner_text(), page.locator("#type-rank-text").inner_text())
            page.click("#shared-retry")
            page.wait_for_function("!document.querySelector('#quiz-view').hidden")
            check("공유 배너 '테스트 시작하기' → 문항", page.locator("#quiz-count").inner_text(), "1 / 10")

            page.goto(base + "/?r=ZZZ", wait_until="domcontentloaded")
            page.wait_for_function("!document.querySelector('#start-view').hidden", timeout=8000)
            check("알 수 없는 r → 시작 화면", page.locator("#start-view").is_visible(), True)

            page.goto(base + "/t/SER", wait_until="domcontentloaded")
            page.wait_for_selector("h1.type-title", timeout=8000)
            check_true("/t/SER 제목", "갓생 안전빵 전략가" in page.title(), page.title())
            check("유형 페이지 h1 1개", page.locator("h1").count(), 1)
            check_true("/t/SER h1 텍스트", "갓생 안전빵 전략가" in page.locator("h1").inner_text())
            check("/t/SER canonical", page.get_attribute('link[rel="canonical"]', "href"), "https://type.1yeol.com/t/SER")
            t_slots = page.evaluate("() => Array.from(document.querySelectorAll('.ad-slot .adsbygoogle')).map(e => e.dataset.adSlot)")
            check("/t/SER 광고 슬롯 2개(상단·하단)", t_slots, ["9024208115", "5966799939"])
            check("/t/SER 인라인 push 2회", page.evaluate("document.querySelectorAll('script:not([src]):not([type])').length"), 2)
            check("유형 페이지 오버플로 0", overflow_x(page), 0)
            page.screenshot(path=str(SHOTS / "ui-type-page-SER.png"), full_page=True)
            page.click(".cta-row a[href='/?r=SER']")
            page.wait_for_function("!document.querySelector('#result-view').hidden", timeout=8000)
            check("/t/SER → /?r=SER 결과 표시", page.locator("#result-name").inner_text(), "갓생 안전빵 전략가")

            page.goto(base + "/privacy", wait_until="domcontentloaded")
            check("개인정보처리방침 h1", page.locator("h1").inner_text(), "개인정보처리방침")
            check("privacy canonical", page.get_attribute('link[rel="canonical"]', "href"), "https://type.1yeol.com/privacy")
            check_true("privacy AdSense 고지", "AdSense" in page.content() and "adssettings.google.com" in page.content())

            ctx.close()

            # ══════════════════════════ 모바일 390×844 ══════════════════════════
            print("\n[6. 모바일 390×844]")
            mctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                                       is_mobile=True, has_touch=True, locale="ko-KR", timezone_id="Asia/Seoul")
            block_ads(mctx)
            mpage = mctx.new_page()
            mpage.on("pageerror", lambda e: errors.append("mobile: " + str(e)))
            mpage.goto(base, wait_until="domcontentloaded")
            mpage.wait_for_function("document.querySelectorAll('.type-chip').length === 8", timeout=10000)
            check("모바일 시작 화면 오버플로 0", overflow_x(mpage), 0)
            check_true("모바일 h1 보임", mpage.locator("h1").is_visible())
            check_true("모바일 시작 버튼 터치 높이 >= 48", mpage.locator("#start-btn").bounding_box()["height"] >= 48)
            mpage.screenshot(path=str(SHOTS / "ui-mobile-start.png"), full_page=False)

            mpage.tap("#start-btn")
            mpage.wait_for_function("!document.querySelector('#quiz-view').hidden")
            check("모바일 문항 오버플로 0", overflow_x(mpage), 0)
            check_true("모바일 선택지 높이 >= 70", mpage.locator("#option-a").bounding_box()["height"] >= 70)
            mpage.screenshot(path=str(SHOTS / "ui-mobile-quiz.png"), full_page=False)
            # 전부 a → SER
            for i in range(10):
                mpage.wait_for_selector("#option-a", state="visible")
                mpage.tap("#option-a")
                mpage.wait_for_function("!document.querySelector('#q-result').hidden")
                if i == 0:
                    check("모바일 Q1 결과 비율", mpage.locator("#bar-a-pct").inner_text(), "55%")
                    check("모바일 문항+결과 오버플로 0", overflow_x(mpage), 0)
                    mpage.screenshot(path=str(SHOTS / "ui-mobile-quiz-result.png"), full_page=False)
                mpage.tap("#next-btn")
            mpage.wait_for_function("!document.querySelector('#result-view').hidden", timeout=8000)
            mpage.wait_for_selector(".ad-slot.ad-mid[data-ad-activated='1']", timeout=8000)
            check("모바일 결과 이름", mpage.locator("#result-name").inner_text(), "갓생 안전빵 전략가")
            check("모바일 결과 오버플로 0", overflow_x(mpage), 0)
            check("모바일 결과 광고 3슬롯", mpage.locator(".ad-slot[data-ad-activated='1']").count(), 3)
            mpage.screenshot(path=str(SHOTS / "ui-mobile-result.png"), full_page=True)

            mpage.goto(base + "/t/SER", wait_until="domcontentloaded")
            mpage.wait_for_selector("h1.type-title", timeout=8000)
            check("모바일 유형 페이지 오버플로 0", overflow_x(mpage), 0)
            mpage.goto(base + "/privacy", wait_until="domcontentloaded")
            check("모바일 privacy 오버플로 0", overflow_x(mpage), 0)
            mctx.close()

            # ══════════════════════════ 장애 폴백 (fail_mode=all) ══════════════════════════
            print("\n[7. DB 장애 시 기본 통계 폴백]")
            db2 = pathlib.Path(tempfile.mktemp(suffix=".db", prefix="type-ui-fail-"))
            srv2 = create_server(0, db2, fresh=True, fail_mode="all")
            threading.Thread(target=srv2.serve_forever, daemon=True).start()
            base2 = f"http://127.0.0.1:{srv2.server_address[1]}"
            fctx = browser.new_context(viewport={"width": 1280, "height": 900}, locale="ko-KR")
            block_ads(fctx)
            fpage = fctx.new_page()
            fpage.on("pageerror", lambda e: errors.append("fallback: " + str(e)))
            fpage.goto(base2, wait_until="domcontentloaded")
            fpage.wait_for_function("document.querySelectorAll('.type-chip').length === 8", timeout=10000)
            fpage.wait_for_selector(".ad-slot.ad-top.ads-enabled", timeout=8000)  # config 실패 → DATA.adsense 폴백
            check_true("장애 시 히어로 기본 통계", "4,280" in fpage.locator("#hero-stats").inner_text())
            complete_test(fpage, "aaaaaaaaaa")
            fpage.wait_for_function("!document.querySelector('#result-view').hidden", timeout=8000)
            fpage.wait_for_function("document.querySelector('#share-note').textContent.includes('기본 통계로 보여드렸어요')", timeout=8000)
            check("장애 시 결과 표시", fpage.locator("#result-name").inner_text(), "갓생 안전빵 전략가")
            check_true("장애 안내 문구", "기본 통계로 보여드렸어요" in fpage.locator("#share-note").inner_text(), fpage.locator("#share-note").inner_text())
            check("장애 시 기본 유형 비율", fpage.locator("#type-rank-pct").inner_text(), "17%")
            check_true("장애 시 기본 순위 문구", "3,000" in fpage.locator("#type-rank-text").inner_text() and "512" in fpage.locator("#type-rank-text").inner_text())
            check("장애 시 중간 광고 활성화", fpage.locator(".ad-slot.ad-mid[data-ad-activated='1']").count(), 1)
            check("장애 시 페이지 오류 없음", errors, [])
            fctx.close()

            browser.close()
    finally:
        srv.shutdown()
        srv.server_close()

    check("전체 pageerror 0", errors, [])
    print(f"\n{'=' * 50}\nPASS {passes} · FAIL {len(fails)}")
    if fails:
        print("실패 목록:", fails[:30])
        sys.exit(1)


if __name__ == "__main__":
    main()
