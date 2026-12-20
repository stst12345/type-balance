-- 현실 밸런스 테스트 (type.1yeol.com) — Cloudflare D1 스키마
-- 익명 집계만 저장한다(개인 식별 정보 없음, IP는 일방향 해시만).

CREATE TABLE IF NOT EXISTS question_votes (
  question_idx INTEGER NOT NULL CHECK (question_idx BETWEEN 1 AND 10),
  choice TEXT NOT NULL CHECK (choice IN ('a', 'b')),
  votes INTEGER NOT NULL DEFAULT 0 CHECK (votes >= 0),
  PRIMARY KEY (question_idx, choice)
);

CREATE TABLE IF NOT EXISTS result_counts (
  type_code TEXT PRIMARY KEY CHECK (length(type_code) = 3),
  count INTEGER NOT NULL DEFAULT 0 CHECK (count >= 0)
);

CREATE TABLE IF NOT EXISTS submissions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  type_code TEXT NOT NULL,
  ip_hash TEXT,
  created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_submissions_ip_time ON submissions(ip_hash, created_at);
CREATE INDEX IF NOT EXISTS idx_submissions_time ON submissions(created_at);
