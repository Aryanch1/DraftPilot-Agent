// DraftPilot Agent engine (mobile and web). Author: Aryanmouli Cherupalli.
// MIT License. Mirrors desktop/agent.py: drafts, readability and style
// analysis, proofreading, outlines, headlines, rewrites, summaries,
// tone and keyword checks, citations, word goal and streak, memory,
// approval inbox, reminders, follow ups, daily briefing. Gemini governs
// general questions through lib/gemini.ts when a key is present; with no
// working key the app says plainly it is in offline demo mode and every
// local tool still works. Nothing is ever sent, posted or published.

const APPROVAL_TTL_HOURS = 48;
const STOPWORDS = new Set(('the a an and or but if then else of at by for with about into to from ' +
  'in on is are was were be been being it its this that these those i you ' +
  'he she we they my your his her our their me him us them as so than too ' +
  'very can will just not no do does did have has had').split(' '));
const FILLER = ['really', 'very', 'just', 'actually', 'basically', 'literally',
  'quite', 'rather', 'simply', 'totally', 'definitely', 'certainly',
  'in order to', 'due to the fact that', 'a lot of', 'lots of',
  'in my opinion', 'i think that', 'it is important to note that'];
const WEASEL = ['many', 'some', 'often', 'usually', 'probably', 'maybe',
  'perhaps', 'various', 'several', 'most', 'generally', 'typically'];
const FORMAL_MAP = { "can't": 'cannot', "won't": 'will not', "don't": 'do not',
  "doesn't": 'does not', "isn't": 'is not', "aren't": 'are not',
  "it's": 'it is', "that's": 'that is', gonna: 'going to', wanna: 'want to',
  kinda: 'somewhat', yeah: 'yes', thanks: 'thank you', hi: 'hello',
  buy: 'purchase', get: 'obtain', show: 'demonstrate', help: 'assist' };
const CASUAL_MAP = { cannot: "can't", 'will not': "won't", 'do not': "don't",
  'does not': "doesn't", 'is not': "isn't", purchase: 'buy', obtain: 'get',
  demonstrate: 'show', assist: 'help', approximately: 'about',
  therefore: 'so', however: 'but', utilize: 'use', commence: 'start' };
const POSITIVE = new Set('great good excellent love happy win best amazing strong clear easy fast bright proud success enjoy wonderful'.split(' '));
const NEGATIVE = new Set('bad poor fail failure hate sad worst weak hard slow dark wrong problem difficult terrible awful broken lose'.split(' '));
const HELP = `DraftPilot commands (plain words work):
- new draft: <title> | <body text>
- drafts / show draft <id or title> / append to draft <id>: <text>
- analyze: <text>   (or: analyze draft <id>)
- proofread: <text> (or: proofread draft <id>)
- outline for <topic> / headlines for <topic>
- shorten: <text> / make formal: <text> / make casual: <text>
- summarize: <text> / tone of: <text>
- keywords in: <text> / keyword density of <word> in: <text>
- citation apa: <author>, <year>, <title>   (mla works too)
- remember my tone is <tone> / remember my audience is <who>
- remember banned words are <a, b> / what do you remember / forget memory
- set word goal 500 / log 300 words / writing streak
- publish draft <id> (asks approval, never posts anything)
- delete all drafts (asks approval first)
- approvals / approve <id> / reject <id> / snooze <id> / edit approval <id>: <note>
- remind me tomorrow at 9am to <thing> / reminders / done reminder <id>
- follow up on <thing> / follow ups / resolve follow up <id>
- briefing / help
Anything else goes to Gemini when a key is set, otherwise offline demo mode says so plainly.`;

function blankState() {
  return { preferences: {}, drafts: [], approvals: [], reminders: [],
    followUps: [], sessions: [],
    counters: { draft: 0, approval: 0, reminder: 0, followUp: 0 } };
}
const wordsOf = (t) => (t || '').match(/[A-Za-z']+/g) || [];
const sentencesOf = (t) => (t || '').split(/[.!?]+/).map((s) => s.trim()).filter(Boolean);
function syllables(word) {
  const w = word.toLowerCase().replace(/'/g, '');
  if (!w) return 0;
  let groups = (w.match(/[aeiouy]+/g) || []).length;
  if (w.endsWith('e') && groups > 1) groups -= 1;
  return Math.max(1, groups);
}
function readability(text) {
  const words = wordsOf(text); const sents = sentencesOf(text);
  if (!words.length || !sents.length) return null;
  const syl = words.reduce((a, w) => a + syllables(w), 0);
  let score = 206.835 - 1.015 * (words.length / sents.length) - 84.6 * (syl / words.length);
  score = Math.max(0, Math.min(100, score));
  const label = score >= 80 ? 'easy, plain language'
    : score >= 60 ? 'standard, clear for most readers'
    : score >= 40 ? 'fairly hard, some dense sentences' : 'hard, academic density';
  return { words: words.length, sentences: sents.length,
    avgSentence: Math.round(10 * words.length / sents.length) / 10,
    score: Math.round(score), label,
    readingMinutes: Math.max(1, Math.round(words.length / 200)) };
}
const esc = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
function analyzeText(text, banned) {
  const stats = readability(text);
  if (!stats) return 'There is no text to analyze yet. Paste some words after the colon.';
  const words = wordsOf(text).map((w) => w.toLowerCase());
  const lower = text.toLowerCase();
  const filler = FILLER.map((f) => [f, (lower.match(new RegExp('\\b' + esc(f) + '\\b', 'g')) || []).length])
    .filter(([, v]) => v);
  const weasel = [...new Set(words.filter((w) => WEASEL.includes(w)))].sort();
  const passive = lower.match(/\b(?:is|are|was|were|be|been|being)\s+\w+(?:ed|en)\b/g) || [];
  const longSents = sentencesOf(text).filter((s) => wordsOf(s).length > 25);
  const counts = {};
  words.forEach((w) => { counts[w] = (counts[w] || 0) + 1; });
  const repeated = Object.entries(counts).filter(([w, c]) => c >= 4 && !STOPWORDS.has(w))
    .sort((a, b) => b[1] - a[1]).slice(0, 5).map(([w]) => w);
  const lines = [
    `Words: ${stats.words} in ${stats.sentences} sentences (average ${stats.avgSentence} words each, about ${stats.readingMinutes} minute read).`,
    `Readability: ${stats.score}/100, ${stats.label}.`,
    `Passive voice hints: ${passive.length}${passive.length ? ` (${passive.slice(0, 3).join(', ')})` : ''}.`,
    `Filler words: ${filler.length ? filler.map(([k, v]) => `${k} x${v}`).join(', ') : 'none found'}.`,
    `Weasel words to make specific: ${weasel.length ? weasel.join(', ') : 'none found'}.`,
    `Long sentences over 25 words: ${longSents.length}.`,
    `Most repeated content words: ${repeated.length ? repeated.join(', ') : 'none stand out'}.`,
  ];
  if (banned && banned.length) {
    const hits = banned.filter((b) => new RegExp('\\b' + esc(b) + '\\b').test(lower));
    lines.push(`Your banned words present: ${hits.length ? hits.join(', ') : 'none'}.`);
  }
  return lines.join('\n');
}
function proofreadText(text) {
  const issues = [];
  if (/  +/.test(text)) issues.push('double spaces found');
  const rep = text.match(/\b(\w+)\s+\1\b/gi) || [];
  rep.forEach((r) => issues.push(`repeated word: '${r}'`));
  if (/(?:^|[.!?]\s+)[a-z]/.test(text)) issues.push('a sentence starts lowercase');
  if (/\s[.,!?;:]/.test(text)) issues.push('space before punctuation');
  if (/[.,!?;:][A-Za-z]/.test(text)) issues.push('missing space after punctuation');
  if (text.trim() && !'.!?"\''.includes(text.trim().slice(-1))) issues.push('no ending punctuation');
  if (/\bi\b/.test(text)) issues.push("lowercase 'i' should be 'I'");
  if (!issues.length) return 'Proofread clean: no double spaces, repeated words, spacing or capitalization issues found by these checks. A human read is still wise.';
  return 'Proofread found:\n' + issues.map((i) => `- ${i}`).join('\n');
}
function shortenText(text) {
  let out = text;
  const replMap = { 'in order to': 'to', 'due to the fact that': 'because', 'a lot of': 'many', 'lots of': 'many' };
  [...FILLER].sort((a, b) => b.length - a.length).forEach((f) => {
    const repl = replMap[f] || '';
    out = out.replace(new RegExp('\\b' + esc(f) + '\\b\\s*', 'gi'), repl ? repl + ' ' : '');
  });
  out = out.replace(/\s+/g, ' ').trim().replace(/\s+([.,!?;:])/g, '$1');
  if (out) out = out[0].toUpperCase() + out.slice(1);
  const before = wordsOf(text).length; const after = wordsOf(out).length;
  return after < before ? `Shortened from ${before} to ${after} words:\n${out}`
    : `Already tight at ${before} words; no filler found to cut:\n${out}`;
}
function swapText(text, mapping, label) {
  let out = text; const changed = [];
  Object.keys(mapping).sort((a, b) => b.length - a.length).forEach((src) => {
    const pattern = new RegExp('\\b' + esc(src) + '\\b', 'gi');
    if (pattern.test(out)) { changed.push(`${src} -> ${mapping[src]}`); out = out.replace(pattern, mapping[src]); }
  });
  if (out) out = out[0].toUpperCase() + out.slice(1);
  return changed.length ? `Made ${label} (${changed.join('; ')}):\n${out}`
    : `No ${label} swaps applied; the text already reads that way:\n${out}`;
}
function summarizeText(text, count = 3) {
  const sents = sentencesOf(text);
  if (sents.length <= count) return 'Short enough already; here it is whole:\n' + text.trim();
  const freq = {};
  wordsOf(text).forEach((w) => { const k = w.toLowerCase(); if (!STOPWORDS.has(k)) freq[k] = (freq[k] || 0) + 1; });
  const scored = sents.map((s, i) => [i, wordsOf(s).reduce((a, w) => a + (freq[w.toLowerCase()] || 0), 0) / Math.max(1, wordsOf(s).length)]);
  const keep = scored.sort((a, b) => b[1] - a[1]).slice(0, count).map(([i]) => i).sort((a, b) => a - b);
  return 'Summary from your own sentences:\n' + keep.map((i) => sents[i]).join('. ') + '.';
}
function toneOf(text) {
  const words = wordsOf(text).map((w) => w.toLowerCase());
  const pos = words.filter((w) => POSITIVE.has(w)).length;
  const neg = words.filter((w) => NEGATIVE.has(w)).length;
  const label = pos === neg ? 'balanced or neutral' : pos > neg ? 'mostly positive' : 'mostly negative';
  return `Tone reads ${label}: ${pos} positive signals, ${neg} negative signals across ${words.length} words. This is a word level estimate, not a verdict on intent.`;
}
function outlineFor(topic, prefs) {
  const lines = [`Outline for ${topic}:`];
  if (prefs.audience) lines.push(`(Written for your remembered audience: ${prefs.audience}.)`);
  lines.push('1. Hook: the surprising fact or problem in one line',
    `2. Why ${topic} matters now, with one concrete example`,
    '3. The main idea in plain words', '4. How it works, step by step',
    '5. What you learned or what changed', '6. Honest limits and what comes next',
    '7. Close: one clear takeaway and a question for readers');
  return lines.join('\n');
}
function headlinesFor(topic) {
  const t = topic.trim().replace(/^(?:a|an|the)\s+/i, ''); const cap = t ? t[0].toUpperCase() + t.slice(1) : t;
  const ideas = [`How ${t} Changed the Way I Work`,
    `${cap}: What I Learned Building It in the Open`, `The Honest Guide to ${t}`,
    `Why ${t} Matters More Than You Think`, `I Tried ${t} So You Do Not Have To Guess`,
    `${cap} Explained in Plain Words`, `Five Lessons From ${t}`];
  return 'Headline ideas:\n' + ideas.map((i) => `- ${i}`).join('\n');
}
const nextId = (state, kind) => { state.counters[kind] += 1; return state.counters[kind]; };
function findDraft(state, ref) {
  const r = ref.trim().toLowerCase();
  return state.drafts.find((d) => String(d.id) === r || d.title.toLowerCase() === r)
    || state.drafts.find((d) => r && d.title.toLowerCase().includes(r)) || null;
}
const bannedOf = (state) => (state.preferences['banned words'] || '')
  .split(',').map((b) => b.trim().toLowerCase()).filter(Boolean);
function expire(state, now) {
  state.approvals.forEach((a) => {
    if (a.status === 'pending' && now - new Date(a.createdAt) > APPROVAL_TTL_HOURS * 3600e3) a.status = 'expired';
  });
}
function askApproval(state, kind, title, risk, consequence, now) {
  const id = nextId(state, 'approval');
  state.approvals.push({ id, kind, title, risk, consequence, status: 'pending',
    createdAt: now.toISOString(), snoozedUntil: null, note: '' });
  return `Approval #${id} created (${risk} risk): ${title}. Consequence: ${consequence} Say approve ${id}, reject ${id}, snooze ${id}, or edit approval ${id}: <note>. It expires in ${APPROVAL_TTL_HOURS} hours.`;
}
const dateKey = (d) => d.toISOString().slice(0, 10);
function streak(state, now) {
  const days = new Set(state.sessions.filter((s) => s.words > 0).map((s) => s.date));
  if (!days.size) return 0;
  let count = 0; const cursor = new Date(now);
  if (!days.has(dateKey(cursor))) cursor.setDate(cursor.getDate() - 1);
  while (days.has(dateKey(cursor))) { count += 1; cursor.setDate(cursor.getDate() - 1); }
  return count;
}
function briefing(state, now) {
  expire(state, now);
  const today = dateKey(now);
  const todayWords = state.sessions.filter((s) => s.date === today).reduce((a, s) => a + s.words, 0);
  const goal = state.preferences['word goal'];
  const pending = state.approvals.filter((a) => a.status === 'pending').length;
  const due = state.reminders.filter((r) => !r.done && new Date(r.due) <= new Date(now.getTime() + 86400e3)).length;
  const openFu = state.followUps.filter((f) => !f.done).length;
  const ready = state.drafts.filter((d) => d.status === 'ready').length;
  const lines = [`Writing briefing for ${today}:`,
    `Drafts: ${state.drafts.length} total, ${ready} marked ready.`,
    `Words logged today: ${todayWords}${goal ? ` of your ${goal} goal.` : '.'}`,
    `Writing streak: ${streak(state, now)} day(s).`,
    `Approvals waiting: ${pending}.`, `Reminders due by tomorrow: ${due}.`,
    `Open follow ups: ${openFu}.`];
  if (state.preferences.tone) lines.push(`Remembered tone: ${state.preferences.tone}.`);
  return lines.join('\n');
}

function handle(state, command, options = {}) {
  const now = options.now ? new Date(options.now) : new Date();
  expire(state, now);
  const raw = (command || '').trim(); const low = raw.toLowerCase();
  const done = (tool, plan, reply, verified = true, mode) => ({
    state, tool, plan, reply, verified, mode: mode || options.mode || 'demo' });
  if (!raw || low === 'help' || low === 'commands') return done('help', 'show commands', HELP);
  if (['briefing', 'daily briefing', 'today'].includes(low)) return done('briefing', 'build briefing from stored state', briefing(state, now));

  let m = raw.match(/^(?:new draft|add draft|draft):\s*(.+?)\s*\|\s*([\s\S]+)/i);
  if (m) {
    const title = m[1].trim(); const body = m[2].trim();
    if (findDraft(state, title)) return done('draft', 'check duplicates first', `A draft titled '${title}' already exists, so nothing was added.`);
    const id = nextId(state, 'draft');
    state.drafts.push({ id, title, body, status: 'draft', createdAt: now.toISOString(), updatedAt: now.toISOString() });
    return done('draft', 'save draft and verify in state',
      `Saved draft #${id} '${title}' with ${wordsOf(body).length} words.`,
      state.drafts.some((d) => d.id === id));
  }
  if (['drafts', 'list drafts', 'my drafts'].includes(low)) {
    if (!state.drafts.length) return done('draft', 'list drafts', 'No drafts yet. Say: new draft: Title | body text');
    return done('draft', 'list drafts', 'Your drafts:\n' + state.drafts.map((d) => `#${d.id} ${d.title} (${wordsOf(d.body).length} words, ${d.status})`).join('\n'));
  }
  m = raw.match(/^show draft\s+(.+)/i);
  if (m) {
    const d = findDraft(state, m[1]);
    return d ? done('draft', 'show draft', `#${d.id} ${d.title} (${wordsOf(d.body).length} words, ${d.status}):\n${d.body}`)
      : done('draft', 'find draft', 'No draft matches that. Say drafts to list them.');
  }
  m = raw.match(/^append to draft\s+(\S+):\s*([\s\S]+)/i);
  if (m) {
    const d = findDraft(state, m[1]);
    if (!d) return done('draft', 'find draft', 'No draft matches that id.');
    d.body = `${d.body.trim()} ${m[2].trim()}`.trim(); d.updatedAt = now.toISOString();
    return done('draft', 'append and recount', `Draft #${d.id} now has ${wordsOf(d.body).length} words.`);
  }
  const verbs = [['analyze', (t) => analyzeText(t, bannedOf(state))],
    ['proofread', proofreadText], ['shorten', shortenText],
    ['summarize', summarizeText], ['tone of', toneOf],
    ['make formal', (t) => swapText(t, FORMAL_MAP, 'formal')],
    ['make casual', (t) => swapText(t, CASUAL_MAP, 'casual')]];
  for (const [verb, fn] of verbs) {
    m = raw.match(new RegExp('^' + esc(verb) + '(?:\\s+draft\\s+(\\S+)|\\s*:\\s*([\\s\\S]+))', 'i'));
    if (m) {
      let text;
      if (m[1]) { const d = findDraft(state, m[1]); if (!d) return done(verb, 'find draft', 'No draft matches that id.'); text = d.body; }
      else text = m[2];
      return done(verb, `run ${verb} locally on the text`, fn(text));
    }
  }
  m = raw.match(/^outline for\s+(.+)/i);
  if (m) return done('outline', 'build outline from topic and memory', outlineFor(m[1].trim(), state.preferences));
  m = raw.match(/^headlines? for\s+(.+)/i);
  if (m) return done('headlines', 'generate headline ideas', headlinesFor(m[1]));
  m = raw.match(/^keywords in:\s*([\s\S]+)/i);
  if (m) {
    const counts = {};
    wordsOf(m[1]).forEach((w) => { const k = w.toLowerCase(); if (!STOPWORDS.has(k) && k.length > 2) counts[k] = (counts[k] || 0) + 1; });
    const top = Object.entries(counts).sort((a, b) => b[1] - a[1]).slice(0, 8);
    const total = Math.max(1, wordsOf(m[1]).length);
    return done('keywords', 'count content words', top.length
      ? 'Top keywords:\n' + top.map(([w, c]) => `- ${w}: ${c} (${Math.round(1000 * c / total) / 10}%)`).join('\n')
      : 'No content words found.');
  }
  m = raw.match(/^keyword density of\s+(\S+)\s+in:\s*([\s\S]+)/i);
  if (m) {
    const word = m[1].toLowerCase();
    const hits = (m[2].toLowerCase().match(new RegExp('\\b' + esc(word) + '\\b', 'g')) || []).length;
    const total = Math.max(1, wordsOf(m[2]).length);
    return done('keywords', 'count exact keyword', `'${word}' appears ${hits} time(s) in ${total} words (${Math.round(10000 * hits / total) / 100}% density).`);
  }
  m = raw.match(/^citation\s+(apa|mla):\s*(.+?),\s*(\d{4}),\s*(.+)/i);
  if (m) {
    const cite = m[1].toLowerCase() === 'apa'
      ? `${m[2].trim()} (${m[3]}). ${m[4].trim()}.`
      : `${m[2].trim()}. "${m[4].trim()}." ${m[3]}.`;
    return done('citation', `format ${m[1].toUpperCase()} citation`, cite);
  }
  m = raw.match(/^remember (?:my |the )?(.+?) (?:is|are)\s+(.+)/i);
  if (m) {
    const key = m[1].trim().toLowerCase();
    state.preferences[key] = m[2].trim();
    return done('memory', 'save preference', `Remembered: ${key} is ${m[2].trim()}. Say what do you remember to view it.`);
  }
  if (['what do you remember', 'memory', 'show memory'].includes(low)) {
    const keys = Object.keys(state.preferences).sort();
    return done('memory', 'read preferences', keys.length
      ? 'I remember:\n' + keys.map((k) => `- ${k}: ${state.preferences[k]}`).join('\n')
      : 'Nothing remembered yet.');
  }
  if (low === 'forget memory' || low === 'clear memory') {
    return done('approval', 'gate memory clearing behind approval',
      askApproval(state, 'clear_memory', 'Clear all remembered preferences', 'medium',
        'Tone, audience, banned words and word goal are forgotten.', now));
  }
  m = low.match(/^set word goal\s+(\d+)/);
  if (m) { state.preferences['word goal'] = m[1]; return done('goal', 'save daily word goal', `Daily word goal set to ${m[1]} words.`); }
  m = low.match(/^log\s+(\d+)\s+words/);
  if (m) {
    const count = parseInt(m[1], 10);
    state.sessions.push({ date: dateKey(now), words: count });
    const today = state.sessions.filter((s) => s.date === dateKey(now)).reduce((a, s) => a + s.words, 0);
    const goal = state.preferences['word goal'];
    const extra = goal ? ` Goal ${goal}: ${today >= parseInt(goal, 10) ? 'reached' : 'not yet'}.` : '';
    return done('goal', 'log session and verify totals',
      `Logged ${count} words. Today: ${today} words.${extra} Streak: ${streak(state, now)} day(s).`);
  }
  if (low === 'writing streak' || low === 'streak') return done('goal', 'compute streak from sessions', `Writing streak: ${streak(state, now)} day(s) with logged words.`);

  m = raw.match(/^publish draft\s+(\S+)/i);
  if (m) {
    const d = findDraft(state, m[1]);
    if (!d) return done('approval', 'find draft', 'No draft matches that id.');
    return done('approval', 'gate publishing behind approval',
      askApproval(state, `publish:${d.id}`, `Mark draft #${d.id} '${d.title}' ready to publish`, 'high',
        'The draft is marked ready only. DraftPilot never posts anything itself; you publish it where you choose.', now));
  }
  if (low === 'delete all drafts' || low === 'clear drafts') {
    return done('approval', 'gate deletion behind approval',
      askApproval(state, 'delete_drafts', `Delete all ${state.drafts.length} draft(s)`, 'high',
        'Every draft is removed permanently.', now));
  }
  if (low === 'approvals' || low === 'approval inbox') {
    const pending = state.approvals.filter((a) => a.status === 'pending');
    return done('approval', 'list pending approvals', pending.length
      ? pending.map((a) => `#${a.id} [${a.risk}] ${a.title} - ${a.consequence}`).join('\n')
      : 'Approval inbox is empty.');
  }
  m = low.match(/^(approve|reject|snooze)\s+(\d+)/);
  if (m) {
    const action = m[1]; const aid = parseInt(m[2], 10);
    const appr = state.approvals.find((a) => a.id === aid);
    if (!appr || appr.status !== 'pending') return done('approval', 'find pending approval', `No pending approval #${aid}. It may have expired after ${APPROVAL_TTL_HOURS} hours.`);
    if (action === 'reject') { appr.status = 'rejected'; return done('approval', 'reject and verify nothing changed', `Rejected approval #${aid}. Nothing was changed.`); }
    if (action === 'snooze') { appr.snoozedUntil = new Date(now.getTime() + 86400e3).toISOString(); return done('approval', 'snooze 24 hours', `Snoozed approval #${aid} for 24 hours. It still expires ${APPROVAL_TTL_HOURS} hours after creation.`); }
    appr.status = 'approved';
    if (appr.kind === 'delete_drafts') {
      const count = state.drafts.length; state.drafts = [];
      return done('approval', 'execute approved deletion and verify', `Approved. Deleted ${count} draft(s); verified ${state.drafts.length} remain.`);
    }
    if (appr.kind === 'clear_memory') {
      state.preferences = {};
      return done('approval', 'execute approved clearing and verify', 'Approved. Memory cleared; verified nothing is remembered.');
    }
    if (appr.kind.startsWith('publish:')) {
      const d = findDraft(state, appr.kind.split(':')[1]);
      if (d) { d.status = 'ready'; return done('approval', 'mark ready and verify status', `Approved. Draft #${d.id} '${d.title}' is marked ready. Nothing was posted anywhere; publishing stays your step.`); }
      return done('approval', 'draft gone', 'Approved, but that draft no longer exists.');
    }
    return done('approval', 'approve', `Approved #${aid}.`);
  }
  m = raw.match(/^edit approval\s+(\d+):\s*(.+)/i);
  if (m) {
    const appr = state.approvals.find((a) => a.id === parseInt(m[1], 10));
    if (!appr || appr.status !== 'pending') return done('approval', 'find pending approval', 'No pending approval with that id.');
    appr.note = m[2].trim();
    return done('approval', 'attach note', `Note saved on approval #${appr.id}: ${appr.note}`);
  }
  m = raw.match(/^remind me\s+(?:(today|tomorrow)\s+)?(?:at\s+(\d{1,2})(?::(\d{2}))?\s*(am|pm)?\s+)?to\s+(.+)/i);
  if (m) {
    const due = new Date(now);
    if ((m[1] || '').toLowerCase() === 'tomorrow') due.setDate(due.getDate() + 1);
    let hour = parseInt(m[2] || '9', 10);
    if ((m[4] || '').toLowerCase() === 'pm' && hour < 12) hour += 12;
    due.setHours(hour, parseInt(m[3] || '0', 10), 0, 0);
    if (due <= now && !m[1]) due.setDate(due.getDate() + 1);
    const id = nextId(state, 'reminder');
    state.reminders.push({ id, title: m[5].trim(), due: due.toISOString(), done: false });
    return done('reminder', 'save reminder', `Reminder #${id}: ${m[5].trim()} at ${due.toISOString().slice(0, 16).replace('T', ' ')}.`);
  }
  if (low === 'reminders') {
    const open = state.reminders.filter((r) => !r.done);
    return done('reminder', 'list reminders', open.length
      ? open.map((r) => `#${r.id} ${r.title} at ${r.due.slice(0, 16).replace('T', ' ')}`).join('\n')
      : 'No open reminders.');
  }
  m = low.match(/^done reminder\s+(\d+)/);
  if (m) {
    const r = state.reminders.find((x) => x.id === parseInt(m[1], 10));
    if (!r) return done('reminder', 'find reminder', 'No reminder with that id.');
    r.done = true;
    return done('reminder', 'close reminder', `Reminder #${r.id} done: ${r.title}`);
  }
  m = raw.match(/^follow up on\s+(.+)/i);
  if (m) {
    const id = nextId(state, 'followUp');
    state.followUps.push({ id, title: m[1].trim(), done: false, createdAt: now.toISOString() });
    return done('followup', 'track open thread', `Follow up #${id} tracked: ${m[1].trim()}. It stays open until you resolve it.`);
  }
  if (low === 'follow ups' || low === 'followups') {
    const open = state.followUps.filter((f) => !f.done);
    return done('followup', 'list open threads', open.length
      ? open.map((f) => `#${f.id} ${f.title}`).join('\n') : 'No open follow ups.');
  }
  m = low.match(/^resolve follow up\s+(\d+)/);
  if (m) {
    const f = state.followUps.find((x) => x.id === parseInt(m[1], 10));
    if (!f) return done('followup', 'find thread', 'No follow up with that id.');
    f.done = true;
    return done('followup', 'close thread', `Follow up #${f.id} resolved: ${f.title}`);
  }
  if (options.geminiAnswer) return done('gemini', 'Gemini governs this general request', options.geminiAnswer, true, 'live');
  return done('demo', 'no local tool matched and no working Gemini key',
    'Offline demo mode: no working Gemini key is set, so I cannot answer that freely. Every local writing tool still works; say help for commands, or set GEMINI_API_KEY and ask again.',
    false, 'demo');
}

module.exports = { blankState, handle, briefing, analyzeText, proofreadText,
  shortenText, summarizeText, toneOf, readability, wordsOf };
