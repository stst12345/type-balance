// 🧠 현실 밸런스 테스트 (type.1yeol.com) — 프론트엔드
// 데이터: window.TYPE_BALANCE_DATA (data.js). 핵심 계산은 window.TypeBalanceCore로도 노출한다(테스트용).
(function (global) {
  'use strict';

  var DATA = global.TYPE_BALANCE_DATA || { questions: [], types: {}, defaultStats: { total: 0, typesTotal: 0, questions: [], types: {} }, axes: {}, services: [] };
  var QUESTION_COUNT = 10;

  // ───────────────────────── 핵심 계산 (순수 함수) ─────────────────────────

  // 10문항 답변(a/b 배열)을 검증하고 3글자 유형 코드를 계산한다. 잘못되면 null.
  // 소비 축은 4문항이라 2-2 동점이 가능 → 동점이면 1번 문항(월급날)의 선택을 따른다.
  function scoreAnswers(answers) {
    if (!Array.isArray(answers) || answers.length !== QUESTION_COUNT) return null;
    var counts = { spend: { S: 0, F: 0 }, time: { E: 0, N: 0 }, relate: { R: 0, M: 0 } };
    for (var i = 0; i < QUESTION_COUNT; i++) {
      var q = DATA.questions[i];
      var ans = answers[i];
      if (!q || (ans !== 'a' && ans !== 'b')) return null;
      var pole = q[ans].pole;
      counts[q.axis][pole] += 1;
    }
    var spend;
    if (counts.spend.S === counts.spend.F) spend = DATA.questions[0][answers[0]].pole;
    else spend = counts.spend.S > counts.spend.F ? 'S' : 'F';
    var time = counts.time.E > counts.time.N ? 'E' : 'N';
    var relate = counts.relate.R > counts.relate.M ? 'R' : 'M';
    var code = spend + time + relate;
    return DATA.types[code] ? code : null;
  }

  function pctOf(part, total) {
    if (!total) return 0;
    return Math.round((part / total) * 100);
  }

  var AXIS_KEYS = ['spend', 'time', 'relate'];

  // 답변 배열 → 3개 축별 선택 개수·우세 극 요약.
  function axisSummary(answers) {
    if (!Array.isArray(answers) || answers.length !== QUESTION_COUNT) return [];
    var counts = { spend: { S: 0, F: 0 }, time: { E: 0, N: 0 }, relate: { R: 0, M: 0 } };
    for (var i = 0; i < QUESTION_COUNT; i++) {
      var q = DATA.questions[i];
      var ans = answers[i];
      if (ans !== 'a' && ans !== 'b') return [];
      counts[q.axis][q[ans].pole] += 1;
    }
    return AXIS_KEYS.map(function (axisKey) {
      var axis = DATA.axes[axisKey];
      var poles = Object.keys(axis.poles);
      var pa = poles[0], pb = poles[1];
      var ca = counts[axisKey][pa], cb = counts[axisKey][pb];
      var winner = ca >= cb ? pa : pb;
      var tie = ca === cb;
      return {
        axis: axisKey,
        label: axis.label,
        poles: poles,
        counts: counts[axisKey],
        total: ca + cb,
        winner: winner,
        tie: tie,
        winnerPole: axis.poles[winner]
      };
    });
  }

  function flipCode(code) {
    var flip = { S: 'F', F: 'S', E: 'N', N: 'E', R: 'M', M: 'R' };
    return code.split('').map(function (ch) { return flip[ch] || ch; }).join('');
  }

  function complementCode(code) { return flipCode(code); }          // 3축 모두 반대
  function rivalCode(code) { return flipCode(code.charAt(0)) + code.slice(1); } // 소비관만 반대

  function formatNumber(n) {
    n = Number(n) || 0;
    return String(n).replace(/\B(?=(\d{3})+(?!\d))/g, ',');
  }

  function cloneDefaultStats() {
    var ds = DATA.defaultStats || { total: 0, typesTotal: 0, questions: [], types: {} };
    return normalizeStats(ds);
  }

  // 서버 응답(또는 기본값)을 안전한 stats 형태로 정규화한다. 모양이 깨졌으면 기본 통계로 폴백.
  function normalizeStats(raw) {
    var ds = DATA.defaultStats || { total: 0, typesTotal: 0, questions: [], types: {} };
    function safeQ(src) {
      var arr = src && Array.isArray(src.questions) ? src.questions : [];
      var out = [];
      for (var i = 1; i <= QUESTION_COUNT; i++) {
        var match = null;
        for (var j = 0; j < arr.length; j++) {
          if (arr[j] && Number(arr[j].q) === i) { match = arr[j]; break; }
        }
        var a = match ? Number(match.a) : NaN;
        var b = match ? Number(match.b) : NaN;
        a = isFinite(a) && a >= 0 ? Math.floor(a) : 0;
        b = isFinite(b) && b >= 0 ? Math.floor(b) : 0;
        var total = a + b;
        var pctA = total ? Math.round((a / total) * 100) : 50;
        out.push({ q: i, a: a, b: b, pctA: pctA, pctB: total ? 100 - pctA : 50 });
      }
      return out;
    }
    function safeTypes(src) {
      var srcTypes = src && src.types && typeof src.types === 'object' ? src.types : {};
      var out = {};
      var total = 0;
      Object.keys(DATA.types).forEach(function (code) {
        var n = Number(srcTypes[code]);
        out[code] = isFinite(n) && n >= 0 ? Math.floor(n) : 0;
        total += out[code];
      });
      return { types: out, total: total };
    }
    var questions = safeQ(raw);
    var t = safeTypes(raw);
    // 서버 stats에 질문/유형이 아예 없으면 기본 통계를 쓴다.
    var allZero = questions.every(function (q) { return q.a + q.b === 0; }) || t.total === 0;
    if (allZero && raw !== ds) return normalizeStats(ds);
    return { total: questions[0].a + questions[0].b, questions: questions, types: t.types, typesTotal: t.total };
  }

  var Core = {
    scoreAnswers: scoreAnswers,
    axisSummary: axisSummary,
    pctOf: pctOf,
    normalizeStats: normalizeStats,
    complementCode: complementCode,
    rivalCode: rivalCode,
    formatNumber: formatNumber
  };
  if (global) global.TypeBalanceCore = Core;

  // 브라우저 환경이 아니면(단위 테스트 등) 여기서 멈춘다.
  if (typeof document === 'undefined') return;
  if (!DATA.questions || DATA.questions.length !== QUESTION_COUNT) return;

  // ───────────────────────── DOM 헬퍼 · 상태 ─────────────────────────

  function $(sel, root) { return (root || document).querySelector(sel); }
  function $$(sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); }

  var state = {
    view: 'start',
    stats: cloneDefaultStats(),
    statsLive: false,
    statsError: false,
    answers: [],
    current: 0,
    locked: false,
    myType: null,
    sharedCode: null,
    submitting: false
  };

  var toastTimer = null;
  function toast(msg) {
    var el = $('#toast');
    if (!el) return;
    el.textContent = msg;
    el.hidden = false;
    if (toastTimer) clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { el.hidden = true; }, 2600);
  }

  function showView(name) {
    state.view = name;
    ['start', 'quiz', 'result'].forEach(function (v) {
      var el = $('#' + v + '-view');
      if (el) el.hidden = (v !== name);
    });
    try { window.scrollTo(0, 0); } catch (e) { /* noop */ }
    if (name === 'result') {
      var mid = $('.ad-slot.ad-mid');
      if (mid && mid.classList.contains('ads-enabled')) activateAd(mid);
    }
  }

  // ───────────────────────── 애드센스 ─────────────────────────

  var parkedAdIns = {};

  function parkAdIns(slotEl) {
    var key = slotEl.getAttribute('data-slot');
    if (parkedAdIns[key]) return;
    var ins = $('.adsbygoogle', slotEl);
    if (ins && ins.parentNode) {
      parkedAdIns[key] = ins;
      ins.parentNode.removeChild(ins);
    }
  }

  function restoreAdIns(slotEl) {
    var key = slotEl.getAttribute('data-slot');
    var ins = parkedAdIns[key];
    if (ins && !ins.parentNode) {
      var ph = $('.ad-placeholder', slotEl);
      if (ph) slotEl.insertBefore(ins, ph); else slotEl.appendChild(ins);
    }
  }

  function activateAd(slotEl) {
    if (!slotEl || slotEl.getAttribute('data-ad-activated') === '1') return;
    if (!slotEl.classList.contains('ads-enabled')) return;
    restoreAdIns(slotEl);
    if (slotEl.offsetParent === null) return; // 안 보이는 슬롯은 보일 때까지 미룸
    slotEl.setAttribute('data-ad-activated', '1');
    try {
      (window.adsbygoogle = window.adsbygoogle || []).push({});
    } catch (e) { /* 로더 미준비 시 무시 */ }
  }

  function applyAdsConfig(adCfg) {
    var cfg = adCfg || DATA.adsense || {};
    var enabled = !!cfg.enabled;
    var slots = cfg.slots || {};
    $$('.ad-slot').forEach(function (slotEl) {
      var key = slotEl.getAttribute('data-slot');
      var ins = $('.adsbygoogle', slotEl);
      var slotVal = slots[key];
      var slotId = typeof slotVal === 'string' ? slotVal : (slotVal && slotVal.id) || '';
      if (ins && slotId) ins.setAttribute('data-ad-slot', slotId);
      var on = !!(enabled && slotId && /^\d{6,}$/.test(slotId) && !/^0+$/.test(slotId));
      slotEl.classList.toggle('ads-enabled', on);
      slotEl.classList.toggle('ads-off', !on);
      if (on) {
        if (slotEl.offsetParent === null) parkAdIns(slotEl);
        else activateAd(slotEl);
      }
    });
  }

  function loadConfig() {
    if (typeof fetch !== 'function') { applyAdsConfig(DATA.adsense); return; }
    fetch('/api/config', { cache: 'no-store' }).then(function (r) { return r.json(); }).then(function (d) {
      if (d && d.ok && d.adsense) applyAdsConfig(d.adsense);
      else applyAdsConfig(DATA.adsense);
    }).catch(function () { applyAdsConfig(DATA.adsense); });
  }

  // ───────────────────────── 통계 ─────────────────────────

  function topTypeInfo(stats) {
    var bestCode = null, bestCount = -1;
    Object.keys(stats.types).forEach(function (code) {
      if (stats.types[code] > bestCount) { bestCount = stats.types[code]; bestCode = code; }
    });
    if (!bestCode || bestCount <= 0) return null;
    var t = DATA.types[bestCode];
    return { code: bestCode, name: t.name, emoji: t.emoji, pct: pctOf(bestCount, stats.typesTotal) };
  }

  function renderStartStats() {
    var el = $('#hero-stats');
    if (!el) return;
    var top = topTypeInfo(state.stats);
    if (!top) { el.innerHTML = '지금까지 <b>' + formatNumber(state.stats.total) + '</b>명 참여'; return; }
    el.innerHTML = '지금까지 <b>' + formatNumber(state.stats.total) + '</b>명 참여 · 가장 많은 유형 <b>' + top.emoji + ' ' + top.name + ' ' + top.pct + '%</b>';
  }

  function loadStats() {
    if (typeof fetch !== 'function') return;
    fetch('/api/stats', { cache: 'no-store' }).then(function (r) { return r.json(); }).then(function (d) {
      if (d && d.ok && d.stats) {
        state.stats = normalizeStats(d.stats);
        state.statsLive = true;
        renderStartStats();
        if (state.view === 'result') renderResultStats();
      }
    }).catch(function () { /* 기본 통계 폴백 유지 */ });
  }

  function submitAnswers(answers) {
    if (state.submitting || typeof fetch !== 'function') return;
    state.submitting = true;
    fetch('/api/submit', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ answers: answers })
    }).then(function (r) { return r.json(); }).then(function (d) {
      state.submitting = false;
      if (d && d.ok && d.stats) {
        state.stats = normalizeStats(d.stats);
        state.statsLive = true;
        state.statsError = false;
      } else {
        state.statsError = true;
      }
      if (state.view === 'result') renderResultStats();
    }).catch(function () {
      state.submitting = false;
      state.statsError = true;
      if (state.view === 'result') renderResultStats();
    });
  }

  // ───────────────────────── 시작 · 문항 ─────────────────────────

  function startQuiz() {
    state.answers = [];
    state.current = 0;
    state.locked = false;
    state.myType = null;
    state.sharedCode = null;
    state.statsError = false;
    if (window.history && window.history.replaceState) {
      try { window.history.replaceState(null, '', window.location.pathname); } catch (e) { /* noop */ }
    }
    showView('quiz');
    renderQuestion();
  }

  function renderQuestion() {
    var q = DATA.questions[state.current];
    if (!q) return;
    $('#question-tag').textContent = q.tag;
    $('#question-title').textContent = q.title;
    ['a', 'b'].forEach(function (ch) {
      var btn = $('#option-' + ch);
      $('.option-label', btn).textContent = q[ch].label;
      $('.option-sub', btn).textContent = q[ch].sub;
      btn.classList.remove('selected', 'dimmed');
      btn.disabled = false;
      btn.setAttribute('aria-pressed', 'false');
    });
    var res = $('#q-result');
    res.hidden = true;
    state.locked = false;

    var n = state.current + 1;
    $('#quiz-count').textContent = n + ' / ' + QUESTION_COUNT;
    var progress = $('#progress');
    if (progress) progress.setAttribute('aria-valuenow', String(n));
    $('#progress-bar').style.width = (n / QUESTION_COUNT * 100) + '%';
    $('#quiz-back').disabled = state.current === 0;
    $('#next-btn').textContent = state.current === QUESTION_COUNT - 1 ? '결과 보기 →' : '다음 질문 →';
  }

  function selectOption(choice) {
    if (state.locked) return;
    var q = DATA.questions[state.current];
    var qStats = state.stats.questions[state.current] || { a: 0, b: 0, pctA: 50, pctB: 50 };
    state.answers[state.current] = choice;
    state.locked = true;

    ['a', 'b'].forEach(function (ch) {
      var btn = $('#option-' + ch);
      btn.disabled = true;
      btn.classList.toggle('selected', ch === choice);
      btn.classList.toggle('dimmed', ch !== choice);
      btn.setAttribute('aria-pressed', ch === choice ? 'true' : 'false');
    });

    var pctA = qStats.pctA, pctB = qStats.pctB;
    $('#bar-a-text').textContent = q.a.label;
    $('#bar-b-text').textContent = q.b.label;
    $('#bar-a-pct').textContent = pctA + '%';
    $('#bar-b-pct').textContent = pctB + '%';
    $('#bar-a-fill').style.width = pctA + '%';
    $('#bar-b-fill').style.width = pctB + '%';
    var total = qStats.a + qStats.b;
    $('#q-result-total').textContent = '· ' + formatNumber(total) + '명 참여';
    var myPct = choice === 'a' ? pctA : pctB;
    var myCount = choice === 'a' ? qStats.a : qStats.b;
    $('#q-result-mine').innerHTML = '나와 같은 선택을 한 사람은 <b>' + myPct + '%</b> (' + formatNumber(myCount) + '명) · 내 선택 <b>' + (choice === 'a' ? 'A' : 'B') + '</b>';
    $('#q-result').hidden = false;
    var nextBtn = $('#next-btn');
    if (nextBtn && nextBtn.focus) { try { nextBtn.focus({ preventScroll: true }); } catch (e) { /* noop */ } }
  }

  function goNext() {
    if (!state.locked) return;
    if (state.current < QUESTION_COUNT - 1) {
      state.current += 1;
      renderQuestion();
      return;
    }
    finishQuiz();
  }

  function goBack() {
    if (state.current <= 0) return;
    state.current -= 1;
    renderQuestion();
  }

  function finishQuiz() {
    var code = scoreAnswers(state.answers);
    if (!code) { toast('답변이 부족해요. 다시 테스트 해주세요.'); startQuiz(); return; }
    state.myType = code;
    state.sharedCode = null;
    showView('result');
    renderResult();
    submitAnswers(state.answers.slice());
  }

  // ───────────────────────── 결과 화면 ─────────────────────────

  function typeByCode(code) { return DATA.types[code] || null; }

  function renderResult() {
    var code = state.myType;
    var t = typeByCode(code);
    if (!t) return;
    var view = $('#result-view');
    if (view) {
      view.style.setProperty('--type-c1', t.color);
      view.style.setProperty('--type-c2', t.color2);
    }
    var card = $('#result-card');
    if (card) {
      card.style.setProperty('--type-c1', t.color);
      card.style.setProperty('--type-c2', t.color2);
    }
    $('#result-emoji').textContent = t.emoji;
    $('#result-name').textContent = t.name;
    $('#result-code').textContent = '유형 코드 ' + t.code;
    $('#result-tagline').textContent = t.tagline;
    var traits = $('#result-traits');
    traits.innerHTML = '';
    t.traits.forEach(function (tr) {
      var li = document.createElement('li');
      li.textContent = tr;
      traits.appendChild(li);
    });
    $('#result-desc').textContent = t.desc;
    $('#result-advice').textContent = '💡 ' + t.advice;

    var comp = typeByCode(complementCode(code));
    var rival = typeByCode(rivalCode(code));
    var match = $('#result-match');
    if (match && comp && rival) {
      match.innerHTML = '환상의 짝꿍은 <b>' + comp.emoji + ' ' + comp.name + '</b> · 소비관이 정반대인 유형은 <b>' + rival.emoji + ' ' + rival.name + '</b>';
    } else if (match) {
      match.textContent = '';
    }

    var isShared = !!state.sharedCode;
    $('#shared-banner').hidden = !isShared;
    $('#personal-analysis').hidden = isShared;
    renderResultStats();
  }

  function renderResultStats() {
    var code = state.myType;
    var t = typeByCode(code);
    if (!t) return;
    var stats = state.stats;

    // 1) 유형 분포 순위
    var count = stats.types[code] || 0;
    var pct = pctOf(count, stats.typesTotal);
    var sorted = Object.keys(stats.types).map(function (c) { return { code: c, count: stats.types[c] }; })
      .sort(function (a, b) { return b.count - a.count; });
    var rankIdx = 0;
    for (var i = 0; i < sorted.length; i++) { if (sorted[i].code === code) { rankIdx = i; break; } }
    var label;
    if (rankIdx === 0) label = '가장 흔한 유형이에요';
    else if (rankIdx === sorted.length - 1) label = '가장 희귀한 유형이에요';
    else if (rankIdx < sorted.length / 2) label = '꽤 많은 편이에요';
    else label = '조금 귀한 편이에요';
    $('#type-rank-pct').textContent = pct + '%';
    $('#type-rank-text').innerHTML = '전체 <b>' + formatNumber(stats.typesTotal) + '</b>명 중 <b>' + formatNumber(count) + '</b>명 · ' + label;

    var dist = $('#type-dist');
    dist.innerHTML = '';
    sorted.forEach(function (row) {
      var rt = DATA.types[row.code];
      if (!rt) return;
      var rowPct = pctOf(row.count, stats.typesTotal);
      var div = document.createElement('div');
      div.className = 'dist-row' + (row.code === code ? ' mine' : '');
      div.innerHTML = '<span class="dist-name">' + rt.emoji + ' ' + rt.name + '</span>' +
        '<span class="dist-track"><span class="dist-fill" style="display:block;width:' + rowPct + '%"></span></span>' +
        '<span class="dist-pct">' + rowPct + '%</span>';
      dist.appendChild(div);
    });

    // 2) 개인 분석 (직접 테스트를 마친 경우에만)
    var hasPersonal = Array.isArray(state.answers) && state.answers.length === QUESTION_COUNT && !state.sharedCode;
    $('#personal-analysis').hidden = !hasPersonal;
    if (hasPersonal) {
      var axesEl = $('#axis-results');
      axesEl.innerHTML = '';
      axisSummary(state.answers).forEach(function (a) {
        var pa = a.poles[0], pb = a.poles[1];
        var ca = a.counts[pa], cb = a.counts[pb];
        var total = a.total || 1;
        var wa = Math.round(ca / total * 100);
        var div = document.createElement('div');
        div.className = 'axis-row';
        div.innerHTML = '<div class="axis-head"><span class="axis-label">' + a.label + '</span>' +
          '<span class="axis-pick">' + a.winnerPole.emoji + ' ' + a.winnerPole.label + '</span></div>' +
          '<div class="axis-track"><div class="axis-side-a" style="width:' + wa + '%"></div><div class="axis-side-b" style="width:' + (100 - wa) + '%"></div></div>' +
          '<div class="axis-ends"><span><b>' + DATA.axes[a.axis].poles[pa].emoji + ' ' + DATA.axes[a.axis].poles[pa].label + ' ' + ca + '</b></span>' +
          '<span><b>' + cb + ' ' + DATA.axes[a.axis].poles[pb].label + ' ' + DATA.axes[a.axis].poles[pb].emoji + '</b></span></div>';
        axesEl.appendChild(div);
      });

      var reviewEl = $('#answer-review');
      reviewEl.innerHTML = '';
      DATA.questions.forEach(function (q, idx) {
        var my = state.answers[idx] === 'b' ? 'b' : 'a';
        var qs = stats.questions[idx] || { pctA: 50, pctB: 50 };
        var li = document.createElement('li');
        li.className = 'review-item';
        li.innerHTML = '<p class="review-q">Q' + (idx + 1) + ' · ' + q.tag + '</p>' +
          '<p class="review-title">' + q.title + '</p>' +
          '<p class="review-my">내 선택: <b>' + (my === 'a' ? 'A' : 'B') + ' · ' + q[my].label + '</b></p>' +
          '<div class="review-bars"><div class="review-bar-a" style="width:' + qs.pctA + '%"></div><div class="review-bar-b" style="width:' + qs.pctB + '%"></div></div>' +
          '<div class="review-pcts"><span>A ' + qs.pctA + '%</span><span>B ' + qs.pctB + '%</span></div>';
        reviewEl.appendChild(li);
      });
    }

    var note = $('#share-note');
    if (note) {
      if (state.statsError) note.textContent = '실시간 통계 서버가 잠시 응답하지 않아 기본 통계로 보여드렸어요. 결과는 그대로예요.';
      else if (state.statsLive) note.textContent = '문항별 비율은 익명 실시간 통계예요. 새로고침하면 조금씩 달라져요.';
      else note.textContent = '기본 통계로 보여드리고 있어요.';
    }
  }

  // ───────────────────────── 결과 카드 PNG (canvas) ─────────────────────────

  function roundRect(ctx, x, y, w, h, r) {
    ctx.beginPath();
    ctx.moveTo(x + r, y);
    ctx.arcTo(x + w, y, x + w, y + h, r);
    ctx.arcTo(x + w, y + h, x, y + h, r);
    ctx.arcTo(x, y + h, x, y, r);
    ctx.arcTo(x, y, x + w, y, r);
    ctx.closePath();
  }

  function wrapLines(ctx, text, maxWidth) {
    var lines = [], line = '';
    for (var i = 0; i < text.length; i++) {
      var test = line + text.charAt(i);
      if (ctx.measureText(test).width > maxWidth && line) {
        lines.push(line);
        line = text.charAt(i);
      } else {
        line = test;
      }
    }
    if (line) lines.push(line);
    return lines;
  }

  function fitFontSize(ctx, text, maxWidth, startSize, minSize, weight) {
    var size = startSize;
    while (size > minSize) {
      ctx.font = (weight || '900') + ' ' + size + 'px ' + FONT;
      if (ctx.measureText(text).width <= maxWidth) break;
      size -= 3;
    }
    return size;
  }

  var FONT = "'Pretendard', 'Apple SD Gothic Neo', 'Noto Sans KR', 'Malgun Gothic', sans-serif";

  function drawResultCard(code) {
    var t = typeByCode(code);
    var canvas = $('#result-canvas');
    if (!t || !canvas) return null;
    var W = 1080, H = 1350;
    canvas.width = W;
    canvas.height = H;
    var ctx = canvas.getContext('2d');

    var grad = ctx.createLinearGradient(0, 0, W, H);
    grad.addColorStop(0, t.color);
    grad.addColorStop(1, t.color2);
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, W, H);

    // 배경 장식 원
    ctx.fillStyle = 'rgba(255,255,255,0.08)';
    ctx.beginPath(); ctx.arc(920, 170, 260, 0, Math.PI * 2); ctx.fill();
    ctx.beginPath(); ctx.arc(110, 1180, 300, 0, Math.PI * 2); ctx.fill();
    ctx.fillStyle = 'rgba(255,255,255,0.06)';
    ctx.beginPath(); ctx.arc(200, 260, 120, 0, Math.PI * 2); ctx.fill();

    ctx.textAlign = 'center';
    ctx.fillStyle = 'rgba(255,255,255,0.9)';
    ctx.font = '700 34px ' + FONT;
    ctx.fillText('현실 밸런스 테스트', W / 2, 108);
    ctx.font = '600 28px ' + FONT;
    ctx.fillStyle = 'rgba(255,255,255,0.75)';
    ctx.fillText('type.1yeol.com', W / 2, 152);

    // 이모지
    ctx.font = '160px ' + FONT;
    ctx.fillStyle = '#ffffff';
    ctx.fillText(t.emoji, W / 2, 388);

    // 유형 이름 (길면 자동 축소)
    var nameSize = fitFontSize(ctx, t.name, W - 140, 92, 52, '900');
    ctx.font = '900 ' + nameSize + 'px ' + FONT;
    ctx.fillStyle = '#ffffff';
    ctx.fillText(t.name, W / 2, 520);
    ctx.font = '700 34px ' + FONT;
    ctx.fillStyle = 'rgba(255,255,255,0.85)';
    ctx.fillText('유형 코드 ' + t.code, W / 2, 578);

    // 태그라인 (2줄까지)
    ctx.font = '700 40px ' + FONT;
    ctx.fillStyle = 'rgba(255,255,255,0.95)';
    var lines = wrapLines(ctx, t.tagline, W - 160);
    if (lines.length > 2) lines = [lines[0], lines.slice(1).join('').slice(0, 28) + '…'];
    lines.forEach(function (ln, i) { ctx.fillText(ln, W / 2, 672 + i * 56); });

    // 3축 칩
    var poles = [0, 1, 2].map(function (i) {
      var axisKey = AXIS_KEYS[i];
      var pole = DATA.axes[axisKey].poles[t.code.charAt(i)];
      return pole.emoji + ' ' + DATA.axes[axisKey].poles[t.code.charAt(i)].label;
    });
    var chipY = 840;
    var chipFont = '800 36px ' + FONT;
    ctx.font = chipFont;
    var chipWidths = poles.map(function (p) { return ctx.measureText(p).width + 56; });
    var gap = 20;
    var totalW = chipWidths.reduce(function (s, w) { return s + w; }, 0) + gap * (poles.length - 1);
    var x = (W - totalW) / 2;
    poles.forEach(function (p, i) {
      ctx.fillStyle = 'rgba(255,255,255,0.18)';
      roundRect(ctx, x, chipY, chipWidths[i], 70, 35);
      ctx.fill();
      ctx.strokeStyle = 'rgba(255,255,255,0.35)';
      ctx.lineWidth = 2;
      roundRect(ctx, x, chipY, chipWidths[i], 70, 35);
      ctx.stroke();
      ctx.fillStyle = '#ffffff';
      ctx.font = chipFont;
      ctx.textAlign = 'center';
      ctx.fillText(p, x + chipWidths[i] / 2, chipY + 48);
      x += chipWidths[i] + gap;
    });

    // 특성 키워드
    ctx.font = '600 30px ' + FONT;
    ctx.fillStyle = 'rgba(255,255,255,0.85)';
    ctx.fillText(t.traits.map(function (tr) { return '# ' + tr; }).join('   '), W / 2, 990);

    // 조언 (짧게 2줄)
    ctx.font = '600 30px ' + FONT;
    ctx.fillStyle = 'rgba(255,255,255,0.9)';
    var advLines = wrapLines(ctx, '💡 ' + t.advice, W - 180);
    if (advLines.length > 2) advLines = [advLines[0], advLines.slice(1).join('').slice(0, 34) + '…'];
    advLines.forEach(function (ln, i) { ctx.fillText(ln, W / 2, 1088 + i * 44); });

    // 하단 CTA 필
    ctx.fillStyle = 'rgba(255,255,255,0.95)';
    roundRect(ctx, W / 2 - 310, 1210, 620, 82, 41);
    ctx.fill();
    ctx.fillStyle = t.color;
    ctx.font = '900 34px ' + FONT;
    ctx.fillText('나도 해보기 → type.1yeol.com', W / 2, 1262);

    return canvas;
  }

  function saveResultPng() {
    var code = state.myType;
    var canvas = drawResultCard(code);
    if (!canvas) return;
    var filename = 'type-balance-' + code + '.png';
    function done(ok) { toast(ok ? '결과 카드 PNG를 저장했어요' : 'PNG 저장을 지원하지 않는 브라우저예요'); }
    if (canvas.toBlob) {
      canvas.toBlob(function (blob) {
        if (!blob) { done(false); return; }
        var url = URL.createObjectURL(blob);
        var a = document.createElement('a');
        a.href = url;
        a.download = filename;
        a.style.display = 'none';
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
        setTimeout(function () { URL.revokeObjectURL(url); }, 1500);
        done(true);
      }, 'image/png');
    } else {
      var a = document.createElement('a');
      a.href = canvas.toDataURL('image/png');
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      done(true);
    }
  }

  // ───────────────────────── 링크 복사 ─────────────────────────

  function shareUrl(code) {
    var base = (DATA.site && DATA.site.url ? DATA.site.url : 'https://type.1yeol.com').replace(/\/$/, '');
    return base + '/t/' + code;
  }

  function copyShareLink() {
    var code = state.myType;
    if (!code) return;
    var link = shareUrl(code);
    function fallback() {
      try {
        var ta = document.createElement('textarea');
        ta.value = link;
        ta.setAttribute('readonly', 'readonly');
        ta.style.position = 'fixed';
        ta.style.left = '-999px';
        document.body.appendChild(ta);
        ta.select();
        var ok = document.execCommand && document.execCommand('copy');
        document.body.removeChild(ta);
        if (ok) { toast('결과 링크가 복사됐어요!'); return; }
      } catch (e) { /* noop */ }
      var note = $('#share-note');
      if (note) note.textContent = '링크: ' + link;
      toast('링크를 직접 복사해 주세요');
    }
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(link).then(function () { toast('결과 링크가 복사됐어요!'); }, fallback);
    } else {
      fallback();
    }
  }

  // ───────────────────────── 초기화 ─────────────────────────

  function enterShared(code) {
    state.myType = code;
    state.sharedCode = code;
    state.answers = [];
    state.locked = true;
    showView('result');
    renderResult();
  }

  function init() {
    $('#start-btn').addEventListener('click', startQuiz);
    var navStart = $('#nav-start');
    if (navStart) navStart.addEventListener('click', startQuiz);
    ['a', 'b'].forEach(function (ch) {
      $('#option-' + ch).addEventListener('click', function () { selectOption(ch); });
    });
    $('#next-btn').addEventListener('click', goNext);
    $('#quiz-back').addEventListener('click', goBack);
    $('#save-png-btn').addEventListener('click', saveResultPng);
    $('#copy-link-btn').addEventListener('click', copyShareLink);
    $('#retry-btn').addEventListener('click', startQuiz);
    var sharedRetry = $('#shared-retry');
    if (sharedRetry) {
      sharedRetry.addEventListener('click', function (ev) {
        if (ev && ev.preventDefault) ev.preventDefault();
        startQuiz();
      });
    }

    loadConfig();
    renderStartStats();

    var shared = null;
    try {
      var params = new URLSearchParams(window.location.search || '');
      var r = (params.get('r') || '').toUpperCase();
      if (r && DATA.types[r]) shared = r;
    } catch (e) { /* noop */ }

    if (shared) enterShared(shared);
    else showView('start');

    loadStats();
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})(typeof window !== 'undefined' ? window : this);
