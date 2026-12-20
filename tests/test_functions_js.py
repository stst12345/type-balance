#!/usr/bin/env python3
"""🧠 현실 밸런스 테스트 — Cloudflare Functions JS · 프론트엔드 코어 JS · 정적 패리티 검사 (Node 없이 QuickJS).

실행: python3 tests/test_functions_js.py
"""
from __future__ import annotations

import itertools
import json
import pathlib
import re
import sys

import quickjs

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from local_server import DATA, pct_of, score_answers  # noqa: E402

passes = 0
fails: list[str] = []


def check(name, got, want):
    global passes
    if got == want:
        passes += 1
    else:
        fails.append(name)
        print(f"  FAIL {name}: {got!r} (기대 {want!r})")


def check_true(name, cond, detail=""):
    global passes
    if cond:
        passes += 1
    else:
        fails.append(name)
        print(f"  FAIL {name}" + (f" — {detail}" if detail else ""))


def load_functions_ctx(fn_src: str) -> quickjs.Context:
    ctx = quickjs.Context()
    ctx.eval(re.sub(r"^export\s+", "", fn_src, flags=re.M))
    return ctx


def load_app_ctx(data_src: str, app_src: str) -> quickjs.Context:
    ctx = quickjs.Context()
    ctx.eval("var window = globalThis;")
    ctx.eval(data_src)
    ctx.eval(app_src)
    return ctx


def main():
    fn_src = (ROOT / "functions" / "api" / "[[path]].js").read_text(encoding="utf-8")
    app_src = (ROOT / "public" / "app.js").read_text(encoding="utf-8")
    data_src = (ROOT / "public" / "data.js").read_text(encoding="utf-8")
    html_src = (ROOT / "public" / "index.html").read_text(encoding="utf-8")
    css_src = (ROOT / "public" / "style.css").read_text(encoding="utf-8")
    privacy = (ROOT / "public" / "privacy.html").read_text(encoding="utf-8")
    notfound = (ROOT / "public" / "404.html").read_text(encoding="utf-8")
    robots = (ROOT / "public" / "robots.txt").read_text(encoding="utf-8")
    sitemap = (ROOT / "public" / "sitemap.xml").read_text(encoding="utf-8")
    ads_txt = (ROOT / "public" / "ads.txt").read_text(encoding="utf-8")
    py_src = (ROOT / "local_server.py").read_text(encoding="utf-8")
    schema = (ROOT / "schema.sql").read_text(encoding="utf-8")

    print("\n[1. JS 문법 검사 — QuickJS]")
    for name, src in [("data.js", data_src), ("app.js", app_src), ("functions/api/[[path]].js", fn_src)]:
        try:
            ctx = quickjs.Context()
            if name == "app.js":
                ctx.eval("var window = globalThis;")
                ctx.eval(data_src)
            cleaned = re.sub(r"^export\s+", "", src, flags=re.M)
            ctx.eval("(function(){ 'use strict';\n" + cleaned + "\n})")
            check_true(f"{name} 문법", True)
        except Exception as e:  # pragma: no cover
            check_true(f"{name} 문법", False, str(e))

    print("\n[2. Functions JS 상수 ↔ site_data.json 패리티]")
    fn = load_functions_ctx(fn_src)
    check("SITE_URL", fn.eval("SITE_URL"), DATA["site"]["url"])
    check("ADSENSE_CLIENT", fn.eval("ADSENSE_CLIENT"), DATA["adsense"]["client"])
    check("ADSENSE_ENABLED", fn.eval("ADSENSE_ENABLED"), DATA["adsense"]["enabled"])
    check("ADSENSE_SLOTS", json.loads(fn.eval("JSON.stringify(ADSENSE_SLOTS)")), DATA["adsense"]["slots"])
    check("QUESTION_COUNT", fn.eval("QUESTION_COUNT"), 10)
    check("TYPE_CODES", json.loads(fn.eval("JSON.stringify(TYPE_CODES)")), list(DATA["types"].keys()))
    js_poles = json.loads(fn.eval("JSON.stringify(Q_POLES)"))
    py_poles = [{"a": q["a"]["pole"], "b": q["b"]["pole"]} for q in DATA["questions"]]
    check("Q_POLES ↔ questions 폴", js_poles, py_poles)
    check("RATE_LIMIT_WINDOW_SEC", fn.eval("RATE_LIMIT_WINDOW_SEC"), 600)
    check("RATE_LIMIT_MAX", fn.eval("RATE_LIMIT_MAX"), 30)

    print("\n[3. Functions scoreAnswers 전수 패리티 (1024 조합) vs Python]")
    combos = [list(c) for c in itertools.product("ab", repeat=10)]
    js_results = json.loads(fn.eval(
        "(function(){ var out=[]; var combos=" + json.dumps(combos) + ";"
        " for (var i=0;i<combos.length;i++) out.push(scoreAnswers(combos[i])); return JSON.stringify(out); })()"
    ))
    py_results = [score_answers(c) for c in combos]
    check("전수 결과 길이", len(js_results), 1024)
    check("JS ↔ Python 전수 일치", js_results, py_results)
    check_true("8유형 모두 등장", len(set(js_results)) == 8 and None not in js_results)

    bad = [None, [], "aaaaaaaaaa", ["a"] * 9, ["a"] * 11, ["a"] * 9 + ["c"], ["A"] * 10, ["a"] * 9 + [1]]
    js_bad = json.loads(fn.eval(
        "(function(){ var bad=" + json.dumps(bad) + "; var out=[];"
        " for (var i=0;i<bad.length;i++) out.push(scoreAnswers(bad[i])); return JSON.stringify(out); })()"
    ))
    check("잘못된 입력 전부 null", js_bad, [None] * len(bad))

    check("pctOf(512,3000)", fn.eval("pctOf(512,3000)"), 17)
    check("pctOf(0,0)", fn.eval("pctOf(0,0)"), 0)
    check("pctOf(2352,4280)", fn.eval("pctOf(2352,4280)"), pct_of(2352, 4280))

    ds = DATA["defaultStats"]
    qrows = []
    for row in ds["questions"]:
        qrows.append({"question_idx": row["q"], "choice": "a", "votes": row["a"]})
        qrows.append({"question_idx": row["q"], "choice": "b", "votes": row["b"]})
    trows = [{"type_code": k, "count": v} for k, v in ds["types"].items()]
    built = json.loads(fn.eval(
        "JSON.stringify(buildStats(" + json.dumps(qrows) + "," + json.dumps(trows) + "))"
    ))
    check("buildStats total", built["total"], 4280)
    check("buildStats 문항 10", len(built["questions"]), 10)
    check("buildStats typesTotal", built["typesTotal"], 3000)
    check("buildStats Q1 pct", (built["questions"][0]["pctA"], built["questions"][0]["pctB"]), (55, 45))
    check("buildStats Q4 pct", (built["questions"][3]["pctA"], built["questions"][3]["pctB"]), (42, 58))
    empty = json.loads(fn.eval("JSON.stringify(buildStats([], []))"))
    check("buildStats 빈 입력 total", empty["total"], 0)
    check("buildStats 빈 입력 유형 키", list(empty["types"].keys()), list(DATA["types"].keys()))

    print("\n[4. 프론트엔드 코어(TypeBalanceCore) — QuickJS]")
    app = load_app_ctx(data_src, app_src)
    check_true("TypeBalanceCore 노출", app.eval("typeof TypeBalanceCore") == "object")
    app_results = json.loads(app.eval(
        "(function(){ var out=[]; var combos=" + json.dumps(combos) + ";"
        " for (var i=0;i<combos.length;i++) out.push(TypeBalanceCore.scoreAnswers(combos[i])); return JSON.stringify(out); })()"
    ))
    check("app.js ↔ functions.js 전수 일치", app_results, js_results)
    check("app.js 잘못된 입력", json.loads(app.eval(
        "(function(){ var bad=" + json.dumps(bad) + "; var out=[];"
        " for (var i=0;i<bad.length;i++) out.push(TypeBalanceCore.scoreAnswers(bad[i])); return JSON.stringify(out); })()"
    )), [None] * len(bad))

    check("complementCode SER", app.eval("TypeBalanceCore.complementCode('SER')"), "FNM")
    check("complementCode FNM", app.eval("TypeBalanceCore.complementCode('FNM')"), "SER")
    check("rivalCode SER", app.eval("TypeBalanceCore.rivalCode('SER')"), "FER")
    check("rivalCode FNM", app.eval("TypeBalanceCore.rivalCode('FNM')"), "SNM")
    check("formatNumber 4280", app.eval("TypeBalanceCore.formatNumber(4280)"), "4,280")
    check("formatNumber 1234567", app.eval("TypeBalanceCore.formatNumber(1234567)"), "1,234,567")
    check("formatNumber 0", app.eval("TypeBalanceCore.formatNumber(0)"), "0")
    check("pctOf 17", app.eval("TypeBalanceCore.pctOf(512,3000)"), 17)

    # normalizeStats — 정상 / 깨진 응답 / 전부 0 → 폴백
    norm_ok = json.loads(app.eval(
        "JSON.stringify(TypeBalanceCore.normalizeStats({total:999,typesTotal:99,questions:["
        "{q:1,a:3,b:1}, {q:2,a:1,b:1}], types:{SER:2,FNM:2}}))"
    ))
    check("normalize 정상 Q1 pct", (norm_ok["questions"][0]["pctA"], norm_ok["questions"][0]["pctB"]), (75, 25))
    check("normalize 정상 Q3 누락 → 0/0", (norm_ok["questions"][2]["a"], norm_ok["questions"][2]["b"], norm_ok["questions"][2]["pctA"]), (0, 0, 50))
    check("normalize 정상 total(서버값 무시, Q1 합)", norm_ok["total"], 4)
    check("normalize 정상 typesTotal", norm_ok["typesTotal"], 4)
    check("normalize 정상 타 유형 0 채움", len(norm_ok["types"]), 8)
    norm_null = json.loads(app.eval("JSON.stringify(TypeBalanceCore.normalizeStats(null))"))
    check("normalize null → 기본 통계", (norm_null["total"], norm_null["typesTotal"]), (4280, 3000))
    norm_broken = json.loads(app.eval("JSON.stringify(TypeBalanceCore.normalizeStats({questions:'x',types:5}))"))
    check("normalize 깨진 응답 → 기본 통계", (norm_broken["total"], norm_broken["typesTotal"]), (4280, 3000))
    norm_zero = json.loads(app.eval(
        "JSON.stringify(TypeBalanceCore.normalizeStats({questions:[{q:1,a:0,b:0}],types:{SER:0}}))"
    ))
    check("normalize 전부 0 → 기본 통계", (norm_zero["total"], norm_zero["typesTotal"]), (4280, 3000))
    norm_neg = json.loads(app.eval(
        "JSON.stringify(TypeBalanceCore.normalizeStats({questions:[{q:1,a:-5,b:'x'},{q:2,a:2,b:2}],types:{SER:'7'}}))"
    ))
    check("normalize 음수/문자 방어", (norm_neg["questions"][0]["a"], norm_neg["questions"][0]["b"], norm_neg["types"]["SER"], norm_neg["typesTotal"]), (0, 0, 7, 7))
    norm_inc = json.loads(app.eval("JSON.stringify(TypeBalanceCore.normalizeStats(" + json.dumps(built) + "))"))
    check("normalize(buildStats 결과) 동일", norm_inc, built)

    ax = json.loads(app.eval("JSON.stringify(TypeBalanceCore.axisSummary(['a','b','a','a','a','b','a','b','b','a']))"))
    check("axisSummary 3축", len(ax), 3)
    check("axisSummary spend", (ax[0]["axis"], ax[0]["counts"], ax[0]["winner"], ax[0]["tie"]), ("spend", {"S": 3, "F": 1}, "S", False))
    check("axisSummary time", (ax[1]["axis"], ax[1]["counts"], ax[1]["winner"]), ("time", {"E": 2, "N": 1}, "E"))
    check("axisSummary relate", (ax[2]["axis"], ax[2]["counts"], ax[2]["winner"]), ("relate", {"R": 1, "M": 2}, "M"))
    ax_tie = json.loads(app.eval("JSON.stringify(TypeBalanceCore.axisSummary(['a','b','a','b','a','a','a','a','a','a']))"))
    check("axisSummary 소비 2-2 tie 표시", ax_tie[0]["tie"], True)
    check("axisSummary 잘못된 입력 → 빈 배열", json.loads(app.eval("JSON.stringify(TypeBalanceCore.axisSummary(['a']))")), [])

    print("\n[5. 정적 HTML · 애드센스 · SEO 패리티]")
    slots = DATA["adsense"]["slots"]
    client = DATA["adsense"]["client"]
    check_true("index 애드센스 로더 1회", html_src.count("adsbygoogle.js?client=" + client) == 1)
    check_true("index google-adsense-account meta", f'<meta name="google-adsense-account" content="{client}">' in html_src)
    for key, slot_id in slots.items():
        check_true(f"index 슬롯 {key} ({slot_id}) 1곳", html_src.count(f'data-ad-slot="{slot_id}"') == 1)
    check_true("슬롯 ID 3개 모두 다름", len(set(slots.values())) == 3)
    check_true("상단 auto/full-width", 'data-ad-format="auto" data-full-width-responsive="true"' in html_src)
    check_true("중간 in-article/fluid", 'data-ad-layout="in-article" data-ad-format="fluid"' in html_src)
    check_true("하단 autorelaxed", 'data-ad-format="autorelaxed"' in html_src)
    check("index push 스크립트 수(인라인 0, app.js가 push)", html_src.count("adsbygoogle = window.adsbygoogle || []).push"), 0)
    check_true("app.js push 호출 존재", "push({})" in app_src)
    check_true("index 상단 슬롯 data-slot=top", 'class="ad-slot ad-top" data-slot="top"' in html_src)
    check_true("index 중간 슬롯 data-slot=mid", 'class="ad-slot ad-mid" data-slot="mid"' in html_src)
    check_true("index 하단 슬롯 data-slot=bottom", 'class="ad-slot ad-bottom" data-slot="bottom"' in html_src)

    check("index h1 개수", len(re.findall(r"<h1\b", html_src)), 1)
    for tag in ("<header", "<main", "<footer", "<article", "<section", "<nav"):
        check_true(f"시맨틱 태그 {tag}>", tag in html_src)
    check_true("canonical", 'rel="canonical" href="https://type.1yeol.com/"' in html_src)
    check_true("og:image", 'property="og:image" content="https://type.1yeol.com/og-image.png"' in html_src)
    check_true("og:title", 'property="og:title"' in html_src)
    check_true("meta description", 'name="description"' in html_src)
    check_true("application/ld+json", 'application/ld+json' in html_src)
    check_true("FAQPage JSON-LD", '"FAQPage"' in html_src)
    for svc in DATA["services"]:
        check_true(f"연관 서비스 링크 {svc['url']}", svc["url"] in html_src)
    for code, t in DATA["types"].items():
        check_true(f"유형 카드 링크 /t/{code}", f'href="/t/{code}"' in html_src)
        check_true(f"유형 이름 {t['name']}", t["name"] in html_src)
    check_true("data.js 로드", '<script src="/data.js"></script>' in html_src)
    check_true("app.js 로드", '<script src="/app.js"></script>' in html_src)
    check_true("canvas 결과 카드", '<canvas id="result-canvas"' in html_src)
    check_true("privacy 링크", 'href="/privacy"' in html_src)
    check_true("privacy.html robots/canonical", 'rel="canonical" href="https://type.1yeol.com/privacy"' in privacy and 'noindex' not in privacy)
    check_true("privacy AdSense 고지", "Google AdSense" in privacy and "adssettings.google.com" in privacy)
    check_true("404.html 존재·noindex", "페이지를 찾을 수 없어요" in notfound and 'name="robots" content="noindex,nofollow"' in notfound)
    check_true("404.html 홈 링크·유형 링크", 'href="/"' in notfound and 'href="/t/SER"' in notfound and 'href="/t/FNM"' in notfound)
    check_true("robots Sitemap", "Sitemap: https://type.1yeol.com/sitemap.xml" in robots and "Disallow: /api/" in robots)
    check("ads.txt", ads_txt.strip(), "google.com, pub-3132562341790872, DIRECT, f08c47fec0942fa0")
    check_true("sitemap lastmod", "<lastmod>2026-12-20</lastmod>" in sitemap)
    check_true("CSS 모바일 뷰포트 규칙", "@media (min-width: 560px)" in css_src and "min-height: 76px" in css_src)
    check_true("CSS 결과카드 그라데이션", "linear-gradient(145deg, var(--type-c1), var(--type-c2))" in css_src)
    check_true("CSS 광고 placeholder 숨김", ".ad-slot.ads-enabled .ad-placeholder { display: none; }" in css_src)

    # app.js의 광고 활성화 로직·핵심 DOM id 존재
    for needle in ("ads-enabled", "parkAdIns", "restoreAdIns", "activateAd", "data-ad-activated", "data-slot"):
        check_true(f"app.js 광고 로직 '{needle}'", needle in app_src)
    for dom_id in ("start-btn", "option-a", "option-b", "q-result", "next-btn", "quiz-back", "progress-bar",
                   "result-name", "result-emoji", "result-code", "result-tagline", "result-traits", "result-desc",
                   "result-advice", "result-match", "type-rank-pct", "type-rank-text", "type-dist", "axis-results",
                   "answer-review", "save-png-btn", "copy-link-btn", "retry-btn", "share-note", "shared-banner",
                   "shared-retry", "result-canvas", "toast", "hero-stats", "personal-analysis"):
        check_true(f"index에 #{dom_id}", f'id="{dom_id}"' in html_src)

    print("\n[6. 스키마 · local_server 패리티]")
    for table in ("question_votes", "result_counts", "submissions"):
        check_true(f"schema 테이블 {table}", f"CREATE TABLE IF NOT EXISTS {table}" in schema)
    check_true("schema question_idx CHECK", "question_idx BETWEEN 1 AND 10" in schema)
    check_true("schema choice CHECK", "choice IN ('a', 'b')" in schema)
    check_true("local_server ADSENSE_ENABLED", "ADSENSE_ENABLED = bool(DATA[\"adsense\"][\"enabled\"])" in py_src)
    check_true("local_server score_answers 존재", "def score_answers(" in py_src)
    check_true("local_server build_stats 존재", "def build_stats(" in py_src)
    wrangler = (ROOT / "wrangler.toml").read_text(encoding="utf-8")
    check_true("wrangler pages output public", 'pages_build_output_dir = "public"' in wrangler)
    check_true("wrangler D1 binding DB", 'binding = "DB"' in wrangler and 'database_name = "type-balance-db"' in wrangler)
    check_true("wrangler compatibility_date", "compatibility_date" in wrangler)

    print(f"\n{'=' * 50}\nPASS {passes} · FAIL {len(fails)}")
    if fails:
        print("실패 목록:", fails[:30])
        sys.exit(1)


if __name__ == "__main__":
    main()
