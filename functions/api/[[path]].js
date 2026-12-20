// 🧠 현실 밸런스 테스트 (type.1yeol.com) — Cloudflare Pages Functions API (D1)
// 라우트: /api/*  (functions/api/[[path]].js)
// 로컬 검증은 local_server.py(SQLite)의 동일 계약 구현으로 수행한다.

export const SITE_URL = 'https://type.1yeol.com';
export const ADSENSE_CLIENT = 'ca-pub-3132562341790872';
export const ADSENSE_ENABLED = true;
export const ADSENSE_SLOTS = { top: '9024208115', mid: '8592963276', bottom: '5966799939' };

// 문항별 선택지(a/b)가 기여하는 밸런스 축 극(pole). 질문 순서 = 1~10번.
export const Q_POLES = [
  { a: 'S', b: 'F' }, // 1 월급날 (소비)
  { a: 'S', b: 'F' }, // 2 반값 세일 (소비)
  { a: 'S', b: 'F' }, // 3 아침 커피 (소비)
  { a: 'S', b: 'F' }, // 4 야근 후 저녁 (소비)
  { a: 'E', b: 'N' }, // 5 남은 연차 5일 (시간·일)
  { a: 'E', b: 'N' }, // 6 토요일 특근 (시간·일)
  { a: 'E', b: 'N' }, // 7 연봉 vs 연차 (시간·일)
  { a: 'R', b: 'M' }, // 8 소개팅 (관계)
  { a: 'R', b: 'M' }, // 9 데이트 코스 (관계)
  { a: 'R', b: 'M' }  // 10 친구가 빌린 10만 원 (관계)
];
export const TYPE_CODES = ['SER', 'SEM', 'SNR', 'SNM', 'FER', 'FEM', 'FNR', 'FNM'];
export const QUESTION_COUNT = 10;
export const RATE_LIMIT_WINDOW_SEC = 600;
export const RATE_LIMIT_MAX = 30;

const JSON_HEADERS = {
  'Content-Type': 'application/json; charset=utf-8',
  'Cache-Control': 'no-store',
  'X-Content-Type-Options': 'nosniff',
  'Referrer-Policy': 'strict-origin-when-cross-origin',
};

export function json(data, status = 200) {
  return new Response(JSON.stringify(data), { status, headers: JSON_HEADERS });
}

// 10문항 답변(a/b 배열)을 검증하고 3-letter 유형 코드를 계산한다. 잘못되면 null.
// 소비 축은 4문항이라 2-2 동점이 가능 → 동점이면 첫 문항(1번 월급날)의 선택을 따른다.
export function scoreAnswers(answers) {
  if (!Array.isArray(answers) || answers.length !== QUESTION_COUNT) return null;
  const c = { S: 0, F: 0, E: 0, N: 0, R: 0, M: 0 };
  for (let i = 0; i < QUESTION_COUNT; i++) {
    const ans = answers[i];
    if (ans !== 'a' && ans !== 'b') return null;
    c[Q_POLES[i][ans]] += 1;
  }
  let spend;
  if (c.S === c.F) spend = Q_POLES[0][answers[0]];
  else spend = c.S > c.F ? 'S' : 'F';
  const time = c.E > c.N ? 'E' : 'N';
  const relate = c.R > c.M ? 'R' : 'M';
  return spend + time + relate;
}

export function pctOf(part, total) {
  if (!total) return 0;
  return Math.round((part / total) * 100);
}

// D1 조회 결과(행 배열)로 클라이언트 계약 형태의 통계 객체를 만든다(순수 함수).
export function buildStats(qRows, tRows) {
  const byQ = {};
  for (const row of qRows || []) {
    const idx = Number(row.question_idx);
    const choice = row.choice === 'b' ? 'b' : 'a';
    const votes = Number(row.votes) || 0;
    if (!byQ[idx]) byQ[idx] = { a: 0, b: 0 };
    byQ[idx][choice] = votes;
  }
  const questions = [];
  for (let i = 1; i <= QUESTION_COUNT; i++) {
    const a = (byQ[i] && byQ[i].a) || 0;
    const b = (byQ[i] && byQ[i].b) || 0;
    const total = a + b;
    const pctA = pctOf(a, total);
    questions.push({ q: i, a, b, pctA, pctB: total ? 100 - pctA : 0 });
  }
  const types = {};
  for (const code of TYPE_CODES) types[code] = 0;
  for (const row of tRows || []) {
    if (Object.prototype.hasOwnProperty.call(types, row.type_code)) {
      types[row.type_code] = Number(row.count) || 0;
    }
  }
  const typesTotal = Object.values(types).reduce((s, n) => s + n, 0);
  const total = questions[0].a + questions[0].b;
  return { total, questions, types, typesTotal };
}

export async function sha256Hex(text) {
  const buf = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(text));
  return Array.from(new Uint8Array(buf)).map((b) => b.toString(16).padStart(2, '0')).join('');
}

async function loadStats(env) {
  const qRes = await env.DB.prepare('SELECT question_idx, choice, votes FROM question_votes').all();
  const tRes = await env.DB.prepare('SELECT type_code, count FROM result_counts').all();
  return buildStats(qRes.results || [], tRes.results || []);
}

async function handleHealth(env) {
  try {
    await env.DB.prepare('SELECT 1 AS one').first();
    return json({ ok: true, db: 'ok', runtime: 'cloudflare-pages-functions' });
  } catch (e) {
    return json({ ok: true, db: 'error', runtime: 'cloudflare-pages-functions' });
  }
}

function handleConfig() {
  return json({
    ok: true,
    siteUrl: SITE_URL,
    adsense: { enabled: ADSENSE_ENABLED, client: ADSENSE_CLIENT, slots: ADSENSE_SLOTS },
    turnstileEnabled: false,
  });
}

async function handleStats(env) {
  try {
    return json({ ok: true, stats: await loadStats(env) });
  } catch (e) {
    return json({ ok: false, error: 'stats_unavailable' }, 503);
  }
}

async function handleSubmit(request, env) {
  let body;
  try {
    body = await request.json();
  } catch (e) {
    return json({ ok: false, error: 'invalid_json' }, 400);
  }
  const answers = body && body.answers;
  const type = scoreAnswers(answers);
  if (!type) return json({ ok: false, error: 'invalid_answers' }, 400);

  try {
    const ip = request.headers.get('CF-Connecting-IP') || 'unknown';
    const ipHash = (await sha256Hex('type-balance:' + ip)).slice(0, 16);
    const now = new Date();
    const nowIso = now.toISOString();
    const cutoffIso = new Date(now.getTime() - RATE_LIMIT_WINDOW_SEC * 1000).toISOString();

    const rl = await env.DB.prepare(
      'SELECT COUNT(*) AS n FROM submissions WHERE ip_hash = ? AND created_at >= ?'
    ).bind(ipHash, cutoffIso).first();
    if (rl && Number(rl.n) >= RATE_LIMIT_MAX) {
      return json({ ok: false, error: 'rate_limited' }, 429);
    }

    const stmts = [];
    for (let i = 0; i < QUESTION_COUNT; i++) {
      stmts.push(env.DB.prepare(
        'INSERT INTO question_votes (question_idx, choice, votes) VALUES (?, ?, 1) ' +
        'ON CONFLICT(question_idx, choice) DO UPDATE SET votes = votes + 1'
      ).bind(i + 1, answers[i]));
    }
    stmts.push(env.DB.prepare(
      'INSERT INTO result_counts (type_code, count) VALUES (?, 1) ' +
      'ON CONFLICT(type_code) DO UPDATE SET count = count + 1'
    ).bind(type));
    stmts.push(env.DB.prepare(
      'INSERT INTO submissions (type_code, ip_hash, created_at) VALUES (?, ?, ?)'
    ).bind(type, ipHash, nowIso));
    await env.DB.batch(stmts);

    const stats = await loadStats(env);
    const count = stats.types[type] || 0;
    return json({
      ok: true,
      type,
      stats,
      rank: { count, pct: pctOf(count, stats.typesTotal) },
    });
  } catch (e) {
    return json({ ok: false, error: 'db_error' }, 500);
  }
}

export async function onRequest(context) {
  const { request, env } = context;
  const url = new URL(request.url);
  const path = url.pathname.replace(/^\/api\/?/, '').replace(/\/+$/, '');
  const method = request.method.toUpperCase();

  if (path === 'health') {
    if (method !== 'GET' && method !== 'HEAD') return json({ ok: false, error: 'method_not_allowed' }, 405);
    return handleHealth(env);
  }
  if (path === 'config') {
    if (method !== 'GET' && method !== 'HEAD') return json({ ok: false, error: 'method_not_allowed' }, 405);
    return handleConfig();
  }
  if (path === 'stats') {
    if (method !== 'GET' && method !== 'HEAD') return json({ ok: false, error: 'method_not_allowed' }, 405);
    return handleStats(env);
  }
  if (path === 'submit') {
    if (method !== 'POST') return json({ ok: false, error: 'method_not_allowed' }, 405);
    return handleSubmit(request, env);
  }
  return json({ ok: false, error: 'not_found' }, 404);
}
