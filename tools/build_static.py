#!/usr/bin/env python3
"""현실 밸런스 테스트 — 정적 산출물 빌드.

data/site_data.json 하나를 단일 원본으로 아래 파일을 생성한다.
  - public/data.js            (브라우저용 데이터 + 폴백 통계)
  - public/t/{CODE}.html      (8개 유형별 정적 공유·SEO 페이지)
  - public/sitemap.xml
  - seed.sql                  (D1 기본 통계 시드)

실행: python3 tools/build_static.py
"""
from __future__ import annotations

import html
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = json.loads((ROOT / "data" / "site_data.json").read_text(encoding="utf-8"))
PUBLIC = ROOT / "public"
SITE_URL = DATA["site"]["url"].rstrip("/")
ADS = DATA["adsense"]
LAST_MOD = "2026-12-20"


def js_data() -> str:
    payload = {
        "site": DATA["site"],
        "adsense": ADS,
        "axes": DATA["axes"],
        "questions": DATA["questions"],
        "types": DATA["types"],
        "defaultStats": DATA["defaultStats"],
        "services": DATA["services"],
    }
    body = json.dumps(payload, ensure_ascii=False, indent=1)
    return (
        "// 현실 밸런스 테스트 — 사이트 데이터 (data/site_data.json에서 생성됨. 직접 수정 금지)\n"
        "window.TYPE_BALANCE_DATA = " + body + ";\n"
    )


def type_page(code: str) -> str:
    t = DATA["types"][code]
    axis_poles = []
    for axis_key in ("spend", "time", "relate"):
        axis = DATA["axes"][axis_key]
        pole = t["code"][("spend", "time", "relate").index(axis_key)]
        axis_poles.append((axis["label"], axis["poles"][pole]))
    traits = "".join(f'<li>{html.escape(x)}</li>' for x in t["traits"])
    axes_html = "".join(
        f'<div class="type-axis"><span class="type-axis-label">{html.escape(label)}</span>'
        f'<strong>{pole["emoji"]} {html.escape(pole["label"])}</strong>'
        f'<span class="type-axis-desc">{html.escape(pole["desc"])}</span></div>'
        for label, pole in axis_poles
    )
    name = html.escape(t["name"])
    tagline = html.escape(t["tagline"])
    desc = html.escape(t["desc"])
    advice = html.escape(t["advice"])
    title = f"{name} ({code}) — 현실 밸런스 테스트 유형 | 1yeol.com"
    description = f"{name}: {t['tagline']} 현실 밸런스 테스트 10문항으로 내 현실 캐릭터를 확인해 보세요."
    return f"""<!doctype html>
<html lang="ko">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
  <title>{title}</title>
  <meta name="description" content="{html.escape(description)}">
  <meta name="robots" content="index,follow">
  <meta name="google-adsense-account" content="{ADS['client']}">
  <meta name="theme-color" content="{t['color']}">
  <link rel="canonical" href="{SITE_URL}/t/{code}">
  <meta property="og:type" content="article">
  <meta property="og:site_name" content="현실 밸런스 테스트">
  <meta property="og:title" content="{name} — 현실 밸런스 테스트">
  <meta property="og:description" content="{tagline}">
  <meta property="og:url" content="{SITE_URL}/t/{code}">
  <meta property="og:locale" content="ko_KR">
  <meta property="og:image" content="{SITE_URL}/og-image.png">
  <meta property="og:image:width" content="1200">
  <meta property="og:image:height" content="630">
  <meta name="twitter:card" content="summary_large_image">
  <meta name="twitter:title" content="{name} — 현실 밸런스 테스트">
  <meta name="twitter:description" content="{tagline}">
  <meta name="twitter:image" content="{SITE_URL}/og-image.png">
  <link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'%3E%3Crect width='64' height='64' rx='16' fill='%234a2b8a'/%3E%3Ctext x='32' y='44' font-size='34' text-anchor='middle' fill='white'%3E%E2%9A%96%3C/text%3E%3C/svg%3E">
  <link rel="stylesheet" href="/style.css">
  <script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client={ADS['client']}" crossorigin="anonymous"></script>
  <script type="application/ld+json">
  {{
    "@context": "https://schema.org",
    "@type": "WebPage",
    "name": "{name}",
    "url": "{SITE_URL}/t/{code}",
    "description": {json.dumps(description, ensure_ascii=False)},
    "isPartOf": {{ "@type": "WebSite", "name": "현실 밸런스 테스트", "url": "{SITE_URL}/" }},
    "inLanguage": "ko-KR"
  }}
  </script>
</head>
<body class="type-page" style="--type-c1:{t['color']};--type-c2:{t['color2']}">
  <header class="site-header">
    <div class="header-inner">
      <a class="brand" href="/" aria-label="현실 밸런스 테스트 홈">
        <span class="brand-mark" aria-hidden="true">⚖️</span>
        <span class="brand-name">현실 밸런스 테스트</span>
      </a>
      <nav class="header-nav" aria-label="주요 메뉴">
        <a class="nav-cta" href="/">테스트 하러 가기</a>
      </nav>
    </div>
  </header>

  <section class="ad-slot ad-top" data-slot="top" aria-label="광고">
    <ins class="adsbygoogle" style="display:block" data-ad-client="{ADS['client']}" data-ad-slot="{ADS['slots']['top']}" data-ad-format="auto" data-full-width-responsive="true"></ins>
  </section>

  <main class="main-wrap type-main">
    <article class="type-article">
      <p class="type-kicker">현실 밸런스 테스트 · 8가지 현실 캐릭터</p>
      <h1 class="type-title"><span class="type-emoji" aria-hidden="true">{t['emoji']}</span> {name}</h1>
      <p class="type-tagline">{tagline}</p>
      <p class="type-code">유형 코드 <b>{code}</b> · {html.escape(' / '.join(p['label'] for _, p in axis_poles))}</p>

      <section class="type-block">
        <h2>이런 사람이에요</h2>
        <p>{desc}</p>
        <ul class="type-traits">{traits}</ul>
      </section>

      <section class="type-block">
        <h2>나의 3가지 밸런스 축</h2>
        <div class="type-axes">{axes_html}</div>
      </section>

      <section class="type-block">
        <h2>한 줄 조언</h2>
        <p>{advice}</p>
      </section>

      <div class="cta-row">
        <a class="btn btn-primary" href="/?r={code}">내 결과로 이 카드 보기</a>
        <a class="btn btn-ghost" href="/">10문항 테스트 시작하기</a>
      </div>
    </article>

    <section class="ad-slot ad-bottom" data-slot="bottom" aria-label="광고">
      <ins class="adsbygoogle" style="display:block" data-ad-format="autorelaxed" data-ad-client="{ADS['client']}" data-ad-slot="{ADS['slots']['bottom']}"></ins>
    </section>
  </main>

  <footer class="site-footer">
    <nav class="footer-nav" aria-label="관련 서비스">
      <a href="/">현실 밸런스 테스트</a>
      <a href="/privacy">개인정보처리방침</a>
    </nav>
    <p class="footer-copy">© 2026 type.1yeol.com · 1yeol.com 생활 도구</p>
  </footer>

  <script>(adsbygoogle = window.adsbygoogle || []).push({{}});</script>
  <script>(adsbygoogle = window.adsbygoogle || []).push({{}});</script>
</body>
</html>
"""


def sitemap() -> str:
    urls = [(f"{SITE_URL}/", "1.0", "daily")]
    for code in DATA["types"]:
        urls.append((f"{SITE_URL}/t/{code}", "0.8", "weekly"))
    urls.append((f"{SITE_URL}/privacy", "0.3", "yearly"))
    rows = "\n".join(
        f"  <url>\n    <loc>{loc}</loc>\n    <lastmod>{LAST_MOD}</lastmod>\n"
        f"    <changefreq>{freq}</changefreq>\n    <priority>{prio}</priority>\n  </url>"
        for loc, prio, freq in urls
    )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"{rows}\n</urlset>\n"
    )


def seed_sql() -> str:
    ds = DATA["defaultStats"]
    lines = ["-- 현실 밸런스 테스트 — D1 기본 통계 시드 (tools/build_static.py 생성)", "BEGIN TRANSACTION;"]
    for q in ds["questions"]:
        lines.append(
            "INSERT INTO question_votes (question_idx, choice, votes) VALUES "
            f"({q['q']}, 'a', {q['a']}) ON CONFLICT(question_idx, choice) DO UPDATE SET votes=excluded.votes;"
        )
        lines.append(
            "INSERT INTO question_votes (question_idx, choice, votes) VALUES "
            f"({q['q']}, 'b', {q['b']}) ON CONFLICT(question_idx, choice) DO UPDATE SET votes=excluded.votes;"
        )
    for code, count in ds["types"].items():
        lines.append(
            "INSERT INTO result_counts (type_code, count) VALUES "
            f"('{code}', {count}) ON CONFLICT(type_code) DO UPDATE SET count=excluded.count;"
        )
    lines.append("COMMIT;")
    return "\n".join(lines) + "\n"


def main() -> None:
    PUBLIC.mkdir(parents=True, exist_ok=True)
    (PUBLIC / "t").mkdir(parents=True, exist_ok=True)
    (PUBLIC / "data.js").write_text(js_data(), encoding="utf-8")
    for code in DATA["types"]:
        (PUBLIC / "t" / f"{code}.html").write_text(type_page(code), encoding="utf-8")
    (PUBLIC / "sitemap.xml").write_text(sitemap(), encoding="utf-8")
    (ROOT / "seed.sql").write_text(seed_sql(), encoding="utf-8")
    print(f"built data.js, {len(DATA['types'])} type pages, sitemap.xml, seed.sql")


if __name__ == "__main__":
    main()
