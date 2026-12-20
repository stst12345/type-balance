#!/usr/bin/env python3
"""🧠 현실 밸런스 테스트 — 데이터 무결성 · 점수계산 · 결과분류 단위 테스트.

실행: python3 tests/test_scoring.py
"""
from __future__ import annotations

import itertools
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import local_server  # noqa: E402
from local_server import (  # noqa: E402
    DATA,
    QUESTION_COUNT,
    Q_POLE_MAP,
    TYPE_CODES,
    build_stats,
    pct_of,
    score_answers,
)

passes = 0
fails: list[str] = []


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


# ───────────────────────── 1. 데이터 무결성 ─────────────────────────

def test_data_integrity():
    print("\n[1. 데이터 무결성]")
    qs = DATA["questions"]
    check("문항 수 10", len(qs), 10)
    check("문항 id 1..10", [q["id"] for q in qs], list(range(1, 11)))
    check("축별 문항 수", {a: sum(1 for q in qs if q["axis"] == a) for a in ("spend", "time", "relate")},
          {"spend": 4, "time": 3, "relate": 3})
    check("문항 태그 중복 없음", len({q["tag"] for q in qs}), 10)
    check("문항 제목 중복 없음", len({q["title"] for q in qs}), 10)

    axis_poles = {k: set(v["poles"].keys()) for k, v in DATA["axes"].items()}
    check("축 극 구성", axis_poles, {"spend": {"S", "F"}, "time": {"E", "N"}, "relate": {"R", "M"}})
    for axis_key, axis in DATA["axes"].items():
        for pole_key, pole in axis["poles"].items():
            check_true(f"축 {axis_key}.{pole_key} 필드", all(pole.get(k) for k in ("label", "emoji", "desc")))

    for q in qs:
        for ch in ("a", "b"):
            opt = q[ch]
            check_true(f"Q{q['id']}.{ch} label/sub/pole", all(opt.get(k) for k in ("label", "sub", "pole")))
            check_true(f"Q{q['id']}.{ch} pole이 축 소속", opt["pole"] in axis_poles[q["axis"]],
                       f"{opt['pole']} not in {axis_poles[q['axis']]}")
        check_true(f"Q{q['id']} a/b 극이 서로 다름", q["a"]["pole"] != q["b"]["pole"])
        check_true(f"Q{q['id']} a/b 라벨 다름", q["a"]["label"] != q["b"]["label"])

    # 바이럴 문항(남은 연차 5일, 수당 vs 휴가)이 실제로 들어있는지
    q5 = qs[4]
    check("Q5 태그", q5["tag"], "남은 연차 5일")
    check("Q5 A=연차수당(효율)", (q5["a"]["pole"], "연차수당" in q5["a"]["label"]), ("E", True))
    check("Q5 B=휴가(낭만)", (q5["b"]["pole"], "쉰다" in q5["b"]["label"]), ("N", True))
    check("Q5 제목에 57만 원", "57만" in q5["title"], True)

    # 8가지 유형
    types = DATA["types"]
    check("유형 수 8", len(types), 8)
    expected_codes = {a + b + c for a in "SF" for b in "EN" for c in "RM"}
    check("유형 코드 8조합 완전", set(types.keys()), expected_codes)
    check("TYPE_CODES 순서", TYPE_CODES, ["SER", "SEM", "SNR", "SNM", "FER", "FEM", "FNR", "FNM"])
    for code, t in types.items():
        check(f"{code} code 필드 일치", t["code"], code)
        check_true(f"{code} 필수 필드", all(t.get(k) for k in ("name", "emoji", "tagline", "desc", "advice", "color", "color2")))
        check_true(f"{code} traits 3개 이상", isinstance(t["traits"], list) and len(t["traits"]) >= 3)
        check_true(f"{code} name 2~16자", 2 <= len(t["name"]) <= 16, t["name"])
        check_true(f"{code} 색상 hex", t["color"].startswith("#") and t["color2"].startswith("#") and len(t["color"]) == 7)
    check("유형 이름 중복 없음", len({t["name"] for t in types.values()}), 8)
    check("유형 태그라인 중복 없음", len({t["tagline"] for t in types.values()}), 8)
    names = {t["name"] for t in types.values()}
    for required in ("갓생 안전빵 전략가", "일단 지르고 보는 플렉스형", "연차까지 돈으로 바꾸는 효율충"):
        check_true(f"필수 유형명 포함: {required}", required in names)

    # 연관 서비스 3개 (브리프 지정)
    svc_urls = [s["url"] for s in DATA["services"]]
    check("연관 서비스 URL", svc_urls, ["https://pick.1yeol.com", "https://salary.1yeol.com", "https://tax.1yeol.com"])

    # 기본 통계
    ds = DATA["defaultStats"]
    check("기본 통계 문항 10", len(ds["questions"]), 10)
    check("기본 total == Q1 합", ds["total"], ds["questions"][0]["a"] + ds["questions"][0]["b"])
    check("기본 total 4280", ds["total"], 4280)
    check("기본 typesTotal == 유형 합", ds["typesTotal"], sum(ds["types"].values()))
    check("기본 유형 키 = 8코드", set(ds["types"].keys()), expected_codes)
    for row in ds["questions"]:
        check_true(f"기본 Q{row['q']} 양수", row["a"] > 0 and row["b"] > 0)
    check("Q5 기본 수당 우세", ds["questions"][4]["a"] > ds["questions"][4]["b"], True)


# ───────────────────────── 2. 점수 계산 (전수 2^10) ─────────────────────────

def test_scoring_exhaustive():
    print("\n[2. 점수 계산 전수 검사 (1024 조합)]")
    combos = list(itertools.product("ab", repeat=QUESTION_COUNT))
    check("조합 수", len(combos), 1024)
    results = {}
    for combo in combos:
        code = score_answers(list(combo))
        results[combo] = code
        if code not in DATA["types"]:
            fails.append(f"invalid code for {combo}: {code}")
    check_true("모든 조합이 유효한 유형 코드", all(v in DATA["types"] for v in results.values()))

    # 8유형 모두 도달 가능한지
    dist = {c: 0 for c in TYPE_CODES}
    for code in results.values():
        dist[code] += 1
    check_true("8유형 모두 도달 가능", all(dist[c] > 0 for c in TYPE_CODES), str(dist))
    check("유형별 조합 수 합 1024", sum(dist.values()), 1024)

    # 결정성
    check("결정성 (동일 입력 → 동일 출력)", score_answers(list("ababababab")), results[tuple("ababababab")])

    # 유형 코드 = 각 축의 우세 극과 일치하는지 전수 확인
    mismatch = 0
    for combo, code in results.items():
        counts = {"S": 0, "F": 0, "E": 0, "N": 0, "R": 0, "M": 0}
        for i, ans in enumerate(combo):
            counts[Q_POLE_MAP[i][0 if ans == "a" else 1]] += 1
        spend = "S" if counts["S"] > counts["F"] else "F"
        if counts["S"] == counts["F"]:
            spend = Q_POLE_MAP[0][0 if combo[0] == "a" else 1]
        time_p = "E" if counts["E"] > counts["N"] else "N"
        relate = "R" if counts["R"] > counts["M"] else "M"
        if spend + time_p + relate != code:
            mismatch += 1
    check("전수 유형 코드 독립 재계산 일치", mismatch, 0)

    # 대표 벡터
    check("전부 A → SER", score_answers(list("aaaaaaaaaa")), "SER")
    check("전부 B → FNM", score_answers(list("bbbbbbbbbb")), "FNM")
    # 소비 4문항: aabb → S 2, F 2 동점 → Q1=a(S) → S
    check("소비 2-2 동점 (Q1=a) → S", score_answers(list("aabb" + "aaa" + "aaa")), "SER")
    # 소비 2-2 동점 (Q1=b) → F
    check("소비 2-2 동점 (Q1=b) → F", score_answers(list("baab" + "aaa" + "aaa")), "FER")
    # 소비 3-1 → 다수
    check("소비 3-1 → F", score_answers(list("abbb" + "aaa" + "aaa")), "FER")
    check("소비 3-1 → S", score_answers(list("aaab" + "aaa" + "aaa")), "SER")
    # 시간축: bbb → N, aab → E, abb → N
    check("시간 2-1 E", score_answers(list("aaaa" + "aab" + "aaa")), "SER")
    check("시간 2-1 N", score_answers(list("aaaa" + "abb" + "aaa")), "SNR")
    check("시간 3-0 N", score_answers(list("aaaa" + "bbb" + "aaa")), "SNR")
    # 관계축: aab → R, abb → M, bbb → M
    check("관계 2-1 R", score_answers(list("aaaa" + "aaa" + "aab")), "SER")
    check("관계 2-1 M", score_answers(list("aaaa" + "aaa" + "abb")), "SEM")
    check("관계 3-0 M", score_answers(list("aaaa" + "aaa" + "bbb")), "SEM")
    # 유형 예시: 갓생 안전빵 전략가
    check("SER 벡터", score_answers(list("aaab" + "aab" + "aab")), "SER")
    # 일단 지르고 보는 플렉스형 (FNR): 소비 F, 시간 N, 관계 R
    check("FNR 벡터", score_answers(list("bbbb" + "bbb" + "aab")), "FNR")
    # 연차까지 돈으로 바꾸는 효율충 (FER): 소비 F, 시간 E, 관계 R
    check("FER 벡터", score_answers(list("bbbb" + "aaa" + "aab")), "FER")


def test_scoring_invalid():
    print("\n[3. 잘못된 입력 처리]")
    bad_inputs = [
        None, [], "aaaaaaaaaa", ["a"] * 9, ["a"] * 11,
        ["a"] * 9 + ["c"], ["A"] * 10, ["a"] * 9 + [1], ["a"] * 9 + [None],
        {"a": 1}, [True] * 10,
    ]
    for i, bad in enumerate(bad_inputs):
        check(f"잘못된 입력 {i} → None", score_answers(bad), None)
    check("tuple 입력 거부", score_answers(tuple("a" * 10)), None)


def test_pct_and_stats():
    print("\n[4. 비율·통계 빌더]")
    check("pct_of 0/0", pct_of(0, 0), 0)
    check("pct_of 1/3", pct_of(1, 3), 33)
    check("pct_of 2/3", pct_of(2, 3), 67)
    check("pct_of 512/3000", pct_of(512, 3000), 17)
    check("pct_of 100/100", pct_of(100, 100), 100)

    ds = DATA["defaultStats"]
    q_rows = []
    for row in ds["questions"]:
        q_rows.append((row["q"], "a", row["a"]))
        q_rows.append((row["q"], "b", row["b"]))
    t_rows = list(ds["types"].items())
    stats = build_stats(q_rows, t_rows)
    check("stats total", stats["total"], 4280)
    check("stats 문항 10", len(stats["questions"]), 10)
    check("stats typesTotal", stats["typesTotal"], 3000)
    check("Q1 pct", (stats["questions"][0]["pctA"], stats["questions"][0]["pctB"]), (55, 45))
    check("Q5 pct", (stats["questions"][4]["pctA"], stats["questions"][4]["pctB"]), (58, 42))
    for q in stats["questions"]:
        check_true(f"Q{q['q']} pct 합 100", q["pctA"] + q["pctB"] == 100)

    # 빈 테이블 → 0/0
    empty = build_stats([], [])
    check("빈 통계 total", empty["total"], 0)
    check("빈 통계 typesTotal", empty["typesTotal"], 0)
    check("빈 통계 pct 0", empty["questions"][0]["pctA"], 0)
    check("빈 통계 유형 키 유지", set(empty["types"].keys()), set(TYPE_CODES))

    # 알 수 없는 유형 코드/질문 무시
    odd = build_stats([(1, "a", 10), (1, "b", 10), (99, "a", 5), (2, "z", 3)],
                      [("SER", 4), ("ZZZ", 99), ("FNM", 6)])
    check("이상 행 무시 total", odd["total"], 20)
    check("이상 유형 무시", (odd["types"]["SER"], odd["types"]["FNM"], odd["typesTotal"]), (4, 6, 10))
    check("이상 choice는 a로 집계", odd["questions"][1]["a"], 3)

    # 증가 반영
    inc_q = [(qq, cc, nn + 1) if (qq == 1 and cc == "a") else (qq, cc, nn) for qq, cc, nn in q_rows]
    inc_t = [("SER", 513) if c == "SER" else (c, n) for c, n in t_rows]
    inc = build_stats(inc_q, inc_t)
    check("제출 1건 후 total", inc["total"], 4281)
    check("제출 1건 후 SER", inc["types"]["SER"], 513)
    check("제출 1건 후 SER pct", pct_of(513, inc["typesTotal"]), 17)


def test_seed_consistency():
    print("\n[5. seed.sql · 정적 산출물 정합성]")
    seed = (ROOT / "seed.sql").read_text(encoding="utf-8")
    ds = DATA["defaultStats"]
    for row in ds["questions"]:
        check_true(f"seed Q{row['q']} a", f"({row['q']}, 'a', {row['a']})" in seed)
        check_true(f"seed Q{row['q']} b", f"({row['q']}, 'b', {row['b']})" in seed)
    for code, n in ds["types"].items():
        check_true(f"seed type {code}", f"('{code}', {n})" in seed)

    data_js = (ROOT / "public" / "data.js").read_text(encoding="utf-8")
    check_true("data.js 최신 defaultStats", '"total": 4280' in data_js and '"SER": 512' in data_js)
    check_true("data.js 질문 제목 포함", "남은 연차 5일" in data_js)

    sitemap = (ROOT / "public" / "sitemap.xml").read_text(encoding="utf-8")
    check_true("sitemap 루트 URL", "<loc>https://type.1yeol.com/</loc>" in sitemap)
    for code in TYPE_CODES:
        check_true(f"sitemap /t/{code}", f"<loc>https://type.1yeol.com/t/{code}</loc>" in sitemap)
    check_true("sitemap privacy", "<loc>https://type.1yeol.com/privacy</loc>" in sitemap)
    check("sitemap URL 수 10", sitemap.count("<loc>"), 10)

    for code, t in DATA["types"].items():
        p = ROOT / "public" / "t" / f"{code}.html"
        check_true(f"/t/{code}.html 존재", p.is_file())
        html = p.read_text(encoding="utf-8")
        check_true(f"/t/{code} 이름", t["name"] in html)
        check_true(f"/t/{code} CTA", f'/?r={code}' in html)
        check_true(f"/t/{code} canonical", f"https://type.1yeol.com/t/{code}" in html)
        check_true(f"/t/{code} 상단 슬롯", DATA["adsense"]["slots"]["top"] in html)
        check_true(f"/t/{code} 하단 슬롯", DATA["adsense"]["slots"]["bottom"] in html)
        check_true(f"/t/{code} ad loader", "adsbygoogle.js?client=ca-pub-3132562341790872" in html)
        check_true(f"/t/{code} description", 'name="description"' in html)


def main():
    test_data_integrity()
    test_scoring_exhaustive()
    test_scoring_invalid()
    test_pct_and_stats()
    test_seed_consistency()
    print(f"\n{'=' * 50}\nPASS {passes} · FAIL {len(fails)}")
    if fails:
        print("실패 목록:", fails[:20])
        sys.exit(1)


if __name__ == "__main__":
    main()
