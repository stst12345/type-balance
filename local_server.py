#!/usr/bin/env python3
"""🧠 현실 밸런스 테스트 — 로컬 D1/SQLite 에뮬레이션 + API 서버.

Cloudflare Pages Functions(`functions/api/[[path]].js`)와 같은 엔드포인트·응답 계약을
로컬 SQLite에서 그대로 구현한다. 실제 API 왕복·브라우저 UI 테스트에 사용한다.

실행:
    python3 local_server.py --port 8790 --fresh
    python3 local_server.py --db /tmp/type-test.db --fresh
"""
from __future__ import annotations

import argparse
import hashlib
import json
import mimetypes
import pathlib
import re
import sqlite3
import sys
import threading
import urllib.parse
from datetime import datetime, timedelta, timezone
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

ROOT = pathlib.Path(__file__).resolve().parent
PUBLIC = ROOT / "public"
DEFAULT_DB = ROOT / "local.db"
DATA = json.loads((ROOT / "data" / "site_data.json").read_text(encoding="utf-8"))

SITE_URL = DATA["site"]["url"].rstrip("/")
ADSENSE_CLIENT = DATA["adsense"]["client"]
ADSENSE_ENABLED = bool(DATA["adsense"]["enabled"])
ADSENSE_SLOTS = dict(DATA["adsense"]["slots"])

QUESTION_COUNT = 10
Q_POLES = [q["axis"] for q in DATA["questions"]]
# 문항별 a/b 선택의 극(pole) — JSON 데이터에서 그대로 읽는다.
Q_POLE_MAP = [(q["a"]["pole"], q["b"]["pole"]) for q in DATA["questions"]]
TYPE_CODES = list(DATA["types"].keys())
RATE_LIMIT_WINDOW_SEC = 600
RATE_LIMIT_MAX = 30

AXIS_OF_QUESTION = [q["axis"] for q in DATA["questions"]]


# ───────────────────────────── 공통 헬퍼 ─────────────────────────────

def utc_now_iso() -> str:
    dt = datetime.now(timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%S.") + f"{dt.microsecond // 1000:03d}Z"


def utc_iso_before(seconds: int) -> str:
    dt = datetime.now(timezone.utc) - timedelta(seconds=seconds)
    return dt.strftime("%Y-%m-%dT%H:%M:%S.") + f"{dt.microsecond // 1000:03d}Z"


def score_answers(answers) -> str | None:
    """10문항 답변(a/b 배열)을 검증하고 3글자 유형 코드를 계산한다. 잘못되면 None.

    소비 축은 4문항이라 2-2 동점이 가능 → 동점이면 1번 문항(월급날)의 선택을 따른다.
    """
    if not isinstance(answers, list) or len(answers) != QUESTION_COUNT:
        return None
    counts = {"S": 0, "F": 0, "E": 0, "N": 0, "R": 0, "M": 0}
    for i, ans in enumerate(answers):
        if ans not in ("a", "b"):
            return None
        pa, pb = Q_POLE_MAP[i]
        counts[pa if ans == "a" else pb] += 1
    if counts["S"] == counts["F"]:
        spend = Q_POLE_MAP[0][0] if answers[0] == "a" else Q_POLE_MAP[0][1]
    else:
        spend = "S" if counts["S"] > counts["F"] else "F"
    time_pole = "E" if counts["E"] > counts["N"] else "N"
    relate = "R" if counts["R"] > counts["M"] else "M"
    code = spend + time_pole + relate
    return code if code in DATA["types"] else None


def pct_of(part: int, total: int) -> int:
    if not total:
        return 0
    return round(part / total * 100)


def build_stats(q_rows, t_rows) -> dict:
    """DB 행 목록으로 클라이언트 계약 형태의 통계 객체를 만든다(JS buildStats와 동일)."""
    by_q: dict[int, dict[str, int]] = {}
    for question_idx, choice, votes in q_rows:
        idx = int(question_idx)
        ch = "b" if choice == "b" else "a"
        by_q.setdefault(idx, {"a": 0, "b": 0})[ch] = int(votes or 0)
    questions = []
    for i in range(1, QUESTION_COUNT + 1):
        a = by_q.get(i, {}).get("a", 0)
        b = by_q.get(i, {}).get("b", 0)
        total = a + b
        pct_a = pct_of(a, total)
        questions.append({"q": i, "a": a, "b": b, "pctA": pct_a, "pctB": (100 - pct_a) if total else 0})
    types = {code: 0 for code in TYPE_CODES}
    for type_code, count in t_rows:
        if type_code in types:
            types[type_code] = int(count or 0)
    types_total = sum(types.values())
    total = questions[0]["a"] + questions[0]["b"]
    return {"total": total, "questions": questions, "types": types, "typesTotal": types_total}


def ip_hash(ip: str) -> str:
    return hashlib.sha256(("type-balance:" + ip).encode("utf-8")).hexdigest()[:16]


def init_db(db_path: pathlib.Path, fresh: bool = True) -> None:
    if fresh and db_path.exists():
        db_path.unlink()
    conn = sqlite3.connect(db_path)
    try:
        conn.executescript((ROOT / "schema.sql").read_text(encoding="utf-8"))
        seed = ROOT / "seed.sql"
        if seed.exists():
            conn.executescript(seed.read_text(encoding="utf-8"))
        conn.commit()
    finally:
        conn.close()


# ───────────────────────────── HTTP 서버 ─────────────────────────────

class TypeBalanceServer(ThreadingHTTPServer):
    allow_reuse_address = True

    def __init__(self, addr, db_path: pathlib.Path, adsense_enabled: bool = True,
                 runtime: str = "local-sqlite", fail_mode: str | None = None, quiet: bool = True):
        self.db_path = db_path
        self.adsense_enabled = adsense_enabled
        self.runtime = runtime
        self.fail_mode = fail_mode  # None | 'stats' | 'submit' | 'all'
        self.quiet = quiet
        super().__init__(addr, Handler)


class Handler(SimpleHTTPRequestHandler):
    server: TypeBalanceServer

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(PUBLIC), **kwargs)

    def log_message(self, fmt, *args):  # 조용히
        if not getattr(self.server, "quiet", True):
            super().log_message(fmt, *args)

    # ── 응답 헬퍼 ──
    def _send_json(self, data: dict, status: int = 200) -> None:
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _db(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.server.db_path, timeout=15)
        conn.row_factory = sqlite3.Row
        return conn

    def _fail(self, mode: str) -> bool:
        fm = self.server.fail_mode
        return fm == "all" or fm == mode

    # ── 라우팅 ──
    def _path(self) -> str:
        return urllib.parse.urlsplit(self.path).path

    def do_GET(self):
        path = self._path()
        if path.startswith("/api/"):
            self._api_get(path[len("/api/"):].strip("/"))
            return
        self._serve_static(path)

    def do_HEAD(self):
        path = self._path()
        if path.startswith("/api/"):
            self._api_get(path[len("/api/"):].strip("/"), head=True)
            return
        self._serve_static(path, head=True)

    def do_POST(self):
        path = self._path()
        if path == "/api/submit":
            self._api_submit()
            return
        if path.startswith("/api/"):
            name = path[len("/api/"):].strip("/")
            if name in ("health", "config", "stats"):
                self._send_json({"ok": False, "error": "method_not_allowed"}, 405)
            else:
                self._send_json({"ok": False, "error": "not_found"}, 404)
            return
        self._send_json({"ok": False, "error": "not_found"}, 404)

    # ── API GET ──
    def _api_get(self, name: str, head: bool = False):
        if name == "health":
            try:
                if self._fail("stats"):
                    raise sqlite3.OperationalError("simulated")
                conn = self._db()
                try:
                    conn.execute("SELECT 1").fetchone()
                finally:
                    conn.close()
                self._send_json({"ok": True, "db": "ok", "runtime": self.server.runtime})
            except Exception:
                self._send_json({"ok": True, "db": "error", "runtime": self.server.runtime})
            return
        if name == "config":
            self._send_json({
                "ok": True,
                "siteUrl": SITE_URL,
                "adsense": {
                    "enabled": self.server.adsense_enabled,
                    "client": ADSENSE_CLIENT,
                    "slots": ADSENSE_SLOTS,
                },
                "turnstileEnabled": False,
            })
            return
        if name == "stats":
            try:
                if self._fail("stats"):
                    raise sqlite3.OperationalError("simulated")
                conn = self._db()
                try:
                    q_rows = conn.execute("SELECT question_idx, choice, votes FROM question_votes").fetchall()
                    t_rows = conn.execute("SELECT type_code, count FROM result_counts").fetchall()
                finally:
                    conn.close()
                stats = build_stats([tuple(r) for r in q_rows], [tuple(r) for r in t_rows])
                self._send_json({"ok": True, "stats": stats})
            except Exception:
                self._send_json({"ok": False, "error": "stats_unavailable"}, 503)
            return
        if name == "submit":
            self._send_json({"ok": False, "error": "method_not_allowed"}, 405)
            return
        self._send_json({"ok": False, "error": "not_found"}, 404)

    # ── API POST /api/submit ──
    def _client_ip(self) -> str:
        hdr = self.headers.get("CF-Connecting-IP") or ""
        if not hdr:
            xff = self.headers.get("X-Forwarded-For") or ""
            hdr = xff.split(",")[0].strip() if xff else ""
        return hdr or self.client_address[0] or "unknown"

    def _api_submit(self):
        try:
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length > 0 else b""
            body = json.loads(raw.decode("utf-8")) if raw else None
        except Exception:
            self._send_json({"ok": False, "error": "invalid_json"}, 400)
            return
        answers = body.get("answers") if isinstance(body, dict) else None
        code = score_answers(answers)
        if not code:
            self._send_json({"ok": False, "error": "invalid_answers"}, 400)
            return
        try:
            if self._fail("submit"):
                raise sqlite3.OperationalError("simulated")
            conn = self._db()
            try:
                ph = ip_hash(self._client_ip())
                cutoff = utc_iso_before(RATE_LIMIT_WINDOW_SEC)
                row = conn.execute(
                    "SELECT COUNT(*) AS n FROM submissions WHERE ip_hash = ? AND created_at >= ?",
                    (ph, cutoff),
                ).fetchone()
                if row and int(row["n"]) >= RATE_LIMIT_MAX:
                    self._send_json({"ok": False, "error": "rate_limited"}, 429)
                    return
                now = utc_now_iso()
                for i, ans in enumerate(answers):
                    conn.execute(
                        "INSERT INTO question_votes (question_idx, choice, votes) VALUES (?, ?, 1) "
                        "ON CONFLICT(question_idx, choice) DO UPDATE SET votes = votes + 1",
                        (i + 1, ans),
                    )
                conn.execute(
                    "INSERT INTO result_counts (type_code, count) VALUES (?, 1) "
                    "ON CONFLICT(type_code) DO UPDATE SET count = count + 1",
                    (code,),
                )
                conn.execute(
                    "INSERT INTO submissions (type_code, ip_hash, created_at) VALUES (?, ?, ?)",
                    (code, ph, now),
                )
                conn.commit()
                q_rows = conn.execute("SELECT question_idx, choice, votes FROM question_votes").fetchall()
                t_rows = conn.execute("SELECT type_code, count FROM result_counts").fetchall()
            finally:
                conn.close()
            stats = build_stats([tuple(r) for r in q_rows], [tuple(r) for r in t_rows])
            count = stats["types"].get(code, 0)
            self._send_json({
                "ok": True,
                "type": code,
                "stats": stats,
                "rank": {"count": count, "pct": pct_of(count, stats["typesTotal"])},
            })
        except Exception:
            self._send_json({"ok": False, "error": "db_error"}, 500)

    # ── 정적 파일 ──
    def _serve_static(self, path: str, head: bool = False):
        rel = path.lstrip("/")
        if rel == "":
            rel = "index.html"
        # 확장자 없는 예쁜 URL → .html
        candidates = [rel]
        if "." not in pathlib.Path(rel).name:
            candidates.append(rel + ".html")
        if rel.startswith("t/"):
            candidates.append(rel)
        target = None
        for cand in candidates:
            p = (PUBLIC / cand).resolve()
            if PUBLIC.resolve() in p.parents and p.is_file():
                target = p
                break
        if target is None:
            not_found = PUBLIC / "404.html"
            if not_found.is_file():
                data = not_found.read_bytes()
                self.send_response(404)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                if not head:
                    self.wfile.write(data)
                return
            self.send_response(404)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            if not head:
                self.wfile.write(b"404 Not Found")
            return
        data = target.read_bytes()
        ctype = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript", "application/json", "application/xml"):
            ctype += "; charset=utf-8"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if not head:
            self.wfile.write(data)


def create_server(port: int = 0, db_path: pathlib.Path | str | None = None, fresh: bool = True,
                  adsense_enabled: bool = True, runtime: str = "local-sqlite",
                  fail_mode: str | None = None) -> TypeBalanceServer:
    db = pathlib.Path(db_path) if db_path else DEFAULT_DB
    if fresh and db.exists():
        db.unlink()
    init_db(db, fresh=True)
    srv = TypeBalanceServer(("127.0.0.1", port), db, adsense_enabled=adsense_enabled,
                            runtime=runtime, fail_mode=fail_mode)
    return srv


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8790)
    ap.add_argument("--db", type=str, default=str(DEFAULT_DB))
    ap.add_argument("--fresh", action="store_true")
    ap.add_argument("--no-ads", action="store_true")
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args()
    srv = create_server(port=args.port, db_path=args.db, fresh=args.fresh, adsense_enabled=not args.no_ads)
    srv.quiet = not args.verbose
    print(f"type-balance local server: http://127.0.0.1:{srv.server_address[1]}  db={args.db}", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()


if __name__ == "__main__":
    main()
