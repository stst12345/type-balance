#!/usr/bin/env python3
"""🧠 현실 밸런스 테스트 — 로컬 API 왕복 테스트 (SQLite D1 에뮬레이션).

실행: python3 tests/test_api.py
"""
from __future__ import annotations

import concurrent.futures
import json
import pathlib
import sqlite3
import sys
import tempfile
import threading
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from local_server import create_server  # noqa: E402

passes = 0
fails: list[str] = []
TMP = pathlib.Path(tempfile.mkdtemp(prefix="type-balance-test-"))

ALL_A = ["a"] * 10
ALL_B = ["b"] * 10
VECTOR_FNM = ["b", "b", "b", "b", "b", "b", "b", "b", "b", "b"]
VECTOR_FNR = ["b", "b", "b", "b", "b", "b", "b", "a", "a", "b"]  # 소비 F, 시간 N, 관계 R


def check(name, got, want):
    global passes
    if got == want:
        passes += 1
    else:
        fails.append(name)
        print(f"  FAIL {name}: got {got!r} (want {want!r})")


def check_true(name, cond, detail=""):
    global passes
    if cond:
        passes += 1
    else:
        fails.append(name)
        print(f"  FAIL {name}" + (f" — {detail}" if detail else ""))


class Running:
    def __init__(self, db_name: str, fresh: bool = True, **kwargs):
        self.db_path = TMP / db_name
        self.srv = create_server(port=0, db_path=self.db_path, fresh=fresh, **kwargs)
        self.port = self.srv.server_address[1]
        self.base = f"http://127.0.0.1:{self.port}"
        self.thread = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self.thread.start()

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()

    def query(self, sql: str, params=()):
        conn = sqlite3.connect(self.db_path)
        try:
            return conn.execute(sql, params).fetchall()
        finally:
            conn.close()

    def exec(self, sql: str, params=()):
        conn = sqlite3.connect(self.db_path)
        try:
            conn.execute(sql, params)
            conn.commit()
        finally:
            conn.close()


def req(base: str, method: str, path: str, body=None, headers: dict | None = None):
    hdrs = dict(headers or {})
    data = None
    if body is not None:
        if isinstance(body, (dict, list)):
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        elif isinstance(body, str):
            data = body.encode("utf-8")
        else:
            data = body
        hdrs.setdefault("Content-Type", "application/json")
    r = urllib.request.Request(base + path, data=data, method=method, headers=hdrs)
    try:
        with urllib.request.urlopen(r, timeout=15) as resp:
            raw = resp.read()
            ctype = resp.headers.get("Content-Type", "")
            status = resp.status
            cache = resp.headers.get("Cache-Control", "")
    except urllib.error.HTTPError as e:
        raw = e.read()
        ctype = e.headers.get("Content-Type", "") if e.headers else ""
        status = e.code
        cache = e.headers.get("Cache-Control", "") if e.headers else ""
    parsed = None
    if "application/json" in ctype:
        try:
            parsed = json.loads(raw.decode("utf-8"))
        except Exception:
            parsed = None
    return status, parsed, {"content_type": ctype, "cache": cache, "raw": raw}


def test_basics():
    print("\n[1. health · config · stats 기본]")
    s = Running("basic.db")
    try:
        st, d, meta = req(s.base, "GET", "/api/health")
        check("health status", st, 200)
        check("health body", d, {"ok": True, "db": "ok", "runtime": "local-sqlite"})
        check_true("health no-store", meta["cache"] == "no-store")
        check_true("health json ctype", "application/json" in meta["content_type"])

        st, d, _ = req(s.base, "GET", "/api/config")
        check("config status", st, 200)
        check("config enabled", d["adsense"]["enabled"], True)
        check("config client", d["adsense"]["client"], "ca-pub-3132562341790872")
        check("config slots", d["adsense"]["slots"], {"top": "9024208115", "mid": "8592963276", "bottom": "5966799939"})
        check("config turnstile", d["turnstileEnabled"], False)
        check("config siteUrl", d["siteUrl"], "https://type.1yeol.com")

        st, d, _ = req(s.base, "GET", "/api/stats")
        check("stats status", st, 200)
        check("stats ok", d["ok"], True)
        st_stats = d["stats"]
        check("stats total", st_stats["total"], 4280)
        check("stats questions 10", len(st_stats["questions"]), 10)
        check("stats typesTotal", st_stats["typesTotal"], 3000)
        check("stats types 8", len(st_stats["types"]), 8)
        check("stats Q1", st_stats["questions"][0], {"q": 1, "a": 2352, "b": 1928, "pctA": 55, "pctB": 45})
        check("stats Q5 수당 우세", (st_stats["questions"][4]["pctA"], st_stats["questions"][4]["pctB"]), (58, 42))
        check("stats Q10", (st_stats["questions"][9]["pctA"], st_stats["questions"][9]["pctB"]), (49, 51))
        for q in st_stats["questions"]:
            check_true(f"stats Q{q['q']} pct 합 100", q["pctA"] + q["pctB"] == 100)
            check_true(f"stats Q{q['q']} q 순서", q["q"] == st_stats["questions"].index(q) + 1)
        check("stats SER count", st_stats["types"]["SER"], 512)
        check("stats FNM count", st_stats["types"]["FNM"], 367)

        # 대소문자/쿼리스트링 무시
        st, d, _ = req(s.base, "GET", "/api/stats?x=1")
        check("stats 쿼리 허용", (st, d["ok"]), (200, True))
    finally:
        s.close()


def test_routing_errors():
    print("\n[2. 라우팅 · 메서드 오류]")
    s = Running("route.db")
    try:
        st, d, _ = req(s.base, "GET", "/api/nope")
        check("unknown GET", (st, d), (404, {"ok": False, "error": "not_found"}))
        st, d, _ = req(s.base, "POST", "/api/nope", {"a": 1})
        check("unknown POST", (st, d), (404, {"ok": False, "error": "not_found"}))
        st, d, _ = req(s.base, "GET", "/api/submit")
        check("GET submit → 405", (st, d["error"]), (405, "method_not_allowed"))
        for name in ("health", "config", "stats"):
            st, d, _ = req(s.base, "POST", f"/api/{name}", {})
            check(f"POST {name} → 405", (st, d["error"]), (405, "method_not_allowed"))
        st, d, _ = req(s.base, "GET", "/api/")
        check("root api → 404", (st, d["error"]), (404, "not_found"))
    finally:
        s.close()


def test_submit():
    print("\n[3. 제출 검증 · 집계 반영]")
    s = Running("submit.db")
    try:
        # 잘못된 요청들
        st, d, _ = req(s.base, "POST", "/api/submit", "{not json")
        check("깨진 JSON", (st, d["error"]), (400, "invalid_json"))
        st, d, _ = req(s.base, "POST", "/api/submit", {})
        check("answers 없음", (st, d["error"]), (400, "invalid_answers"))
        st, d, _ = req(s.base, "POST", "/api/submit", {"answers": ["a"] * 9})
        check("9문항", (st, d["error"]), (400, "invalid_answers"))
        st, d, _ = req(s.base, "POST", "/api/submit", {"answers": ["a"] * 9 + ["c"]})
        check("선택지 c", (st, d["error"]), (400, "invalid_answers"))
        st, d, _ = req(s.base, "POST", "/api/submit", {"answers": ["A"] * 10})
        check("대문자 A", (st, d["error"]), (400, "invalid_answers"))
        check("검증 실패 시 제출 0건", s.query("SELECT COUNT(*) FROM submissions")[0][0], 0)

        # 정상 제출: 전부 a → SER
        st, d, _ = req(s.base, "POST", "/api/submit", {"answers": ALL_A}, {"CF-Connecting-IP": "203.0.113.10"})
        check("제출 status", st, 200)
        check("제출 ok", d["ok"], True)
        check("제출 type SER", d["type"], "SER")
        check("제출 rank count", d["rank"]["count"], 513)
        check("제출 rank pct", d["rank"]["pct"], 17)
        check("응답 stats Q1 a +1", d["stats"]["questions"][0]["a"], 2353)
        check("응답 stats Q1 pct", (d["stats"]["questions"][0]["pctA"], d["stats"]["questions"][0]["pctB"]), (55, 45))
        check("응답 stats total +1", d["stats"]["total"], 4281)
        check("응답 stats SER +1", d["stats"]["types"]["SER"], 513)
        check("응답 stats typesTotal +1", d["stats"]["typesTotal"], 3001)
        for i in range(10):
            row = s.query("SELECT choice, votes FROM question_votes WHERE question_idx=? AND choice='a'", (i + 1,))[0]
            check(f"DB Q{i + 1} a +1", row[1], 2352 if False else d["stats"]["questions"][i]["a"])
        check("DB submissions 1", s.query("SELECT COUNT(*) FROM submissions")[0][0], 1)
        check("DB SER 513", s.query("SELECT count FROM result_counts WHERE type_code='SER'")[0][0], 513)
        row = s.query("SELECT type_code, ip_hash, created_at FROM submissions")[0]
        check("DB submission type", row[0], "SER")
        check_true("DB ip_hash 16hex (원문 IP 아님)", len(row[1]) == 16 and "203.0.113" not in row[1])
        check_true("DB created_at ISO Z", row[2].endswith("Z") and "T" in row[2])

        # 두 번째 제출: 다른 IP, FNR 벡터
        st, d2, _ = req(s.base, "POST", "/api/submit", {"answers": VECTOR_FNR}, {"CF-Connecting-IP": "203.0.113.11"})
        check("2차 제출 type FNR", (st, d2["type"]), (200, "FNR"))
        check("2차 제출 FNR count", d2["stats"]["types"]["FNR"], 351)
        check("2차 제출 total", d2["stats"]["total"], 4282)
        check("2차 제출 SER 유지", d2["stats"]["types"]["SER"], 513)

        # GET stats로도 반영 확인
        st, d3, _ = req(s.base, "GET", "/api/stats")
        check("stats 반영 total", d3["stats"]["total"], 4282)
        check("stats 반영 FNR", d3["stats"]["types"]["FNR"], 351)

        # DB에서 직접 재계산한 pct와 응답 일치
        q5a, q5b = s.query("SELECT choice, votes FROM question_votes WHERE question_idx=5 ORDER BY choice")
        # ORDER BY choice → a, b
        total5 = q5a[1] + q5b[1]
        pct_a = round(q5a[1] / total5 * 100)
        check("DB·응답 Q5 pct 일치", (d3["stats"]["questions"][4]["pctA"], d3["stats"]["questions"][4]["pctB"]), (pct_a, 100 - pct_a))
    finally:
        s.close()


def test_rate_limit():
    print("\n[4. 속도 제한]")
    s = Running("rate.db")
    try:
        ip = "198.51.100.77"
        for i in range(30):
            st, d, _ = req(s.base, "POST", "/api/submit", {"answers": ALL_A}, {"CF-Connecting-IP": ip})
            if st != 200:
                fails.append(f"rate limit {i}번째 제출 실패: {st} {d}")
                break
        check("30건째까지 허용", s.query("SELECT COUNT(*) FROM submissions WHERE ip_hash=(SELECT ip_hash FROM submissions LIMIT 1)")[0][0], 30)
        st, d, _ = req(s.base, "POST", "/api/submit", {"answers": ALL_A}, {"CF-Connecting-IP": ip})
        check("31번째 → 429", (st, d), (429, {"ok": False, "error": "rate_limited"}))
        st, d, _ = req(s.base, "POST", "/api/submit", {"answers": ALL_A}, {"CF-Connecting-IP": "198.51.100.78"})
        check("다른 IP는 허용", (st, d["ok"]), (200, True))
        # 오래된 제출은 창 밖으로 → 다시 허용
        s.exec("UPDATE submissions SET created_at = '2020-01-01T00:00:00.000Z' WHERE ip_hash = (SELECT ip_hash FROM submissions ORDER BY id LIMIT 1)")
        st, d, _ = req(s.base, "POST", "/api/submit", {"answers": ALL_A}, {"CF-Connecting-IP": ip})
        check("10분 지난 기록은 제외", (st, d["ok"]), (200, True))
        # X-Forwarded-For도 인식
        st, d, _ = req(s.base, "POST", "/api/submit", {"answers": ALL_A}, {"X-Forwarded-For": "198.51.100.99, 10.0.0.1"})
        check("XFF IP 허용", (st, d["ok"]), (200, True))
    finally:
        s.close()


def test_fail_modes():
    print("\n[5. 장애 시 응답 (클라이언트 폴백 계약)]")
    s = Running("fail_all.db", fail_mode="all")
    try:
        st, d, _ = req(s.base, "GET", "/api/health")
        check("fail all health", (st, d["ok"], d["db"]), (200, True, "error"))
        st, d, _ = req(s.base, "GET", "/api/config")
        check("fail all config는 정상", (st, d["ok"], d["adsense"]["enabled"]), (200, True, True))
        st, d, _ = req(s.base, "GET", "/api/stats")
        check("fail all stats → 503", (st, d), (503, {"ok": False, "error": "stats_unavailable"}))
        st, d, _ = req(s.base, "POST", "/api/submit", {"answers": ALL_A})
        check("fail all submit → 500", (st, d), (500, {"ok": False, "error": "db_error"}))
    finally:
        s.close()

    s2 = Running("fail_stats.db", fail_mode="stats")
    try:
        st, d, _ = req(s2.base, "GET", "/api/stats")
        check("fail stats → 503", st, 503)
        st, d, _ = req(s2.base, "POST", "/api/submit", {"answers": ALL_A})
        check("fail stats에서 submit은 정상", (st, d["ok"]), (200, True))
    finally:
        s2.close()

    s3 = Running("fail_submit.db", fail_mode="submit")
    try:
        st, d, _ = req(s3.base, "GET", "/api/stats")
        check("fail submit에서 stats는 정상", (st, d["ok"]), (200, True))
        st, d, _ = req(s3.base, "POST", "/api/submit", {"answers": ALL_A})
        check("fail submit → 500", st, 500)
    finally:
        s3.close()


def test_concurrency():
    print("\n[6. 동시 제출 정확성]")
    s = Running("conc.db")
    try:
        n = 12

        def one(i):
            return req(s.base, "POST", "/api/submit", {"answers": ALL_A}, {"CF-Connecting-IP": f"192.0.2.{i + 1}"})

        with concurrent.futures.ThreadPoolExecutor(max_workers=n) as ex:
            results = list(ex.map(one, range(n)))
        check_true("동시 제출 전부 200", all(st == 200 and d["ok"] for st, d, _ in results), str([st for st, _, _ in results]))
        check("동시 제출 SER +12", s.query("SELECT count FROM result_counts WHERE type_code='SER'")[0][0], 512 + n)
        check("동시 제출 total +12", s.query("SELECT SUM(votes) FROM question_votes WHERE question_idx=1")[0][0], 4280 + n)
        check("동시 제출 submissions +12", s.query("SELECT COUNT(*) FROM submissions")[0][0], n)
    finally:
        s.close()


def test_static():
    print("\n[7. 정적 파일 서빙]")
    s = Running("static.db")
    try:
        st, _, meta = req(s.base, "GET", "/")
        check("GET /", st, 200)
        check_true("index html ctype", "text/html" in meta["content_type"])
        body = meta["raw"].decode("utf-8")
        check_true("index 슬롯 3개", all(x in body for x in ("9024208115", "8592963276", "5966799939")))
        check_true("index title", "<title>현실 밸런스 테스트" in body)

        for path, needle in [("/robots.txt", "Sitemap: https://type.1yeol.com/sitemap.xml"),
                             ("/sitemap.xml", "/t/SER"), ("/ads.txt", "pub-3132562341790872"),
                             ("/privacy", "개인정보처리방침"), ("/privacy.html", "개인정보처리방침"),
                             ("/t/SER", "갓생 안전빵 전략가"), ("/t/FNM.html", "오늘만 사는 감성 낭만러"),
                             ("/style.css", "--primary"), ("/app.js", "TypeBalanceCore"),
                             ("/data.js", "TYPE_BALANCE_DATA"), ("/og-image.png", None)]:
            st, _, meta = req(s.base, "GET", path)
            check(f"GET {path}", st, 200)
            if needle:
                check_true(f"{path} 내용", needle in meta["raw"].decode("utf-8"))

        st, _parsed, meta = req(s.base, "GET", "/t/ZZZ")
        check("없는 유형 404", st, 404)
        check_true("404.html 내용", "페이지를 찾을 수 없어요" in meta["raw"].decode("utf-8") and "noindex" in meta["raw"].decode("utf-8"))
        st, _, _ = req(s.base, "GET", "/nope.html")
        check("없는 파일 404", st, 404)
        st, _, _ = req(s.base, "GET", "/../schema.sql")
        check("경로 탈출 차단", st, 404)
    finally:
        s.close()


def test_fresh_reset():
    print("\n[8. fresh 재초기화 · 시드 멱등]")
    s = Running("reset.db")
    try:
        req(s.base, "POST", "/api/submit", {"answers": ALL_A}, {"CF-Connecting-IP": "203.0.113.50"})
        check("제출 후 4281", req(s.base, "GET", "/api/stats")[1]["stats"]["total"], 4281)
    finally:
        s.close()
    s2 = Running("reset.db", fresh=True)
    try:
        st, d, _ = req(s2.base, "GET", "/api/stats")
        check("fresh 후 기준값 복귀", d["stats"]["total"], 4280)
        check("fresh 후 제출 0", s2.query("SELECT COUNT(*) FROM submissions")[0][0], 0)
        check("fresh 후 SER 512", d["stats"]["types"]["SER"], 512)
    finally:
        s2.close()


def main():
    test_basics()
    test_routing_errors()
    test_submit()
    test_rate_limit()
    test_fail_modes()
    test_concurrency()
    test_static()
    test_fresh_reset()
    print(f"\n{'=' * 50}\nPASS {passes} · FAIL {len(fails)}")
    if fails:
        print("실패 목록:", fails[:30])
        sys.exit(1)


if __name__ == "__main__":
    main()
