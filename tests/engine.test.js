// DraftPilot engine tests. Author: Aryanmouli Cherupalli.
const test = require('node:test');
const assert = require('node:assert');
const { blankState, handle, analyzeText, proofreadText, shortenText } = require('../lib/engine');

const NOW = new Date('2026-12-25T09:30:00');
const run = (s, cmd, now = NOW) => handle(s, cmd, { now });

test('draft save, duplicate refused, append recounts', () => {
  const s = blankState();
  assert.match(run(s, 'new draft: Morning Pages | I wrote three clear pages today.').reply, /Saved draft #1/);
  assert.match(run(s, 'new draft: Morning Pages | other words').reply, /already exists/);
  assert.match(run(s, 'append to draft 1: Then coffee.').reply, /now has 8 words/);
});

test('analyze flags filler, passive, banned', () => {
  const out = analyzeText('The report was written very quickly by many people. It is really just synergy synergy synergy synergy.', ['synergy']);
  assert.match(out, /Passive voice hints: 1/);
  assert.match(out, /banned words present: synergy/);
});

test('proofread catches and clears', () => {
  assert.match(proofreadText('the the cat  sat .i ran'), /repeated word/);
  assert.match(proofreadText('The cat sat. I ran home.'), /clean/);
});

test('shorten cuts filler', () => {
  const out = shortenText('I really just want to say that we basically shipped it in order to learn.');
  assert.match(out, /Shortened from/);
});

test('formal and casual swaps', () => {
  const s = blankState();
  assert.match(run(s, "make formal: I can't buy it, thanks").reply, /cannot/);
  assert.match(run(s, 'make casual: I cannot purchase it').reply, /can't/);
});

test('outline uses remembered audience, headlines seven', () => {
  const s = blankState();
  run(s, 'remember my audience is new developers');
  assert.match(run(s, 'outline for daily agents').reply, /new developers/);
  assert.strictEqual((run(s, 'headlines for writing agents').reply.match(/- /g) || []).length, 7);
});

test('keywords, density, citations', () => {
  const s = blankState();
  assert.match(run(s, 'keywords in: agents agents agents write drafts and agents learn').reply, /agents: 4/);
  assert.match(run(s, 'keyword density of agents in: agents write and agents learn').reply, /40%/);
  assert.strictEqual(run(s, 'citation apa: Cherupalli, A., 2026, DraftPilot').reply,
    'Cherupalli, A. (2026). DraftPilot.');
});

test('word goal, log, streak', () => {
  const s = blankState();
  run(s, 'set word goal 500');
  assert.match(run(s, 'log 320 words').reply, /not yet/);
  assert.match(run(s, 'log 200 words').reply, /reached/);
  run(s, 'log 100 words', new Date('2026-12-24T09:30:00'));
  assert.match(run(s, 'writing streak').reply, /2 day/);
});

test('publish needs approval and never posts', () => {
  const s = blankState();
  run(s, 'new draft: Launch | We shipped the writing agent today.');
  assert.match(run(s, 'publish draft 1').reply, /Approval #1/);
  assert.strictEqual(s.drafts[0].status, 'draft');
  assert.match(run(s, 'approve 1').reply, /Nothing was posted/);
  assert.strictEqual(s.drafts[0].status, 'ready');
});

test('delete reject keeps, approve deletes, expiry works', () => {
  const s = blankState();
  run(s, 'new draft: Keep | these words stay here');
  run(s, 'delete all drafts'); run(s, 'reject 1');
  assert.strictEqual(s.drafts.length, 1);
  run(s, 'delete all drafts');
  assert.match(run(s, 'approve 2', new Date('2026-12-27T11:00:00')).reply, /expired/);
});

test('reminders, follow ups, briefing, demo honesty', () => {
  const s = blankState();
  assert.match(run(s, 'remind me tomorrow at 9am to edit the launch draft').reply, /Reminder #1/);
  run(s, 'follow up on editor reply');
  assert.match(run(s, 'briefing').reply, /Writing briefing/);
  const r = run(s, 'write me a poem about the moon please');
  assert.strictEqual(r.tool, 'demo');
  assert.match(r.reply, /Offline demo mode/);
});
