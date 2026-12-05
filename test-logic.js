// Run the workflow's own deterministic Code JS offline in Node against all
// 5 fixtures (Validate -> Gate -> Score -> Rank) and assert the expected
// rankings. The AI nodes are not run here — live tests cover them.
const fs = require('fs');
const path = require('path');

const STAGED = '/home/hatch/workspace/linkedin/staged/2026-12-04-waitlist-filler';
const wf = JSON.parse(fs.readFileSync(path.join(STAGED, 'waitlist.json'), 'utf8'));

function jsOf(name) {
  const n = wf.nodes.find(x => x.name === name);
  if (!n) throw new Error('node not found: ' + name);
  return n.parameters.jsCode;
}

function run(js, input) {
  const fn = new Function('$json', '$', js);
  const out = fn(input, () => { throw new Error('$() not supported offline'); });
  return out[0].json;
}

const EXPECTED = {
  a: { ranked: [['Sara', 99], ['Bilal', 89], ['Ayesha', 80], ['Zain', 52]], gated: [['Omar', 81]], unknown: [], offer: 'Sara', match: 'EXACT', recovered: 450 },
  b: { ranked: [['Ayesha', 80], ['Zain', 52]], gated: [], unknown: [], offer: 'Ayesha', match: 'PARTIAL', recovered: 450 },
  c: { ranked: [['Bilal', 89], ['Ayesha', 80]], gated: [['Sara', 99]], unknown: [], offer: 'Bilal', match: 'EXACT', recovered: 450 },
  d: { ranked: [['Sara', 99], ['Bilal', 89]], gated: [], unknown: ['Danish'], offer: 'Sara', match: 'EXACT', recovered: 450 },
  e: { ranked: [['Hina', 94], ['Maryam', 94], ['Ayesha', 80]], gated: [], unknown: [], offer: 'Hina', match: 'EXACT', recovered: 450 },
};

let failures = 0;
for (const tid of ['a', 'b', 'c', 'd', 'e']) {
  const payload = JSON.parse(fs.readFileSync(path.join(STAGED, 'tests', `test-${tid}.json`), 'utf8'));
  const v = run(jsOf('Validate Slot'), { body: payload });
  const g = run(jsOf('Gate Eligibility'), v);
  const s = run(jsOf('Score Waitlist'), g);
  const r = run(jsOf('Rank + Tie-Break'), s);
  const exp = EXPECTED[tid];
  const gotRanked = r.ranked.map(x => [x.name, x.score]);
  const gotGated = r.gatedOut.map(x => [x.name, x.score]);
  const gotUnknown = r.unknownEntries.map(x => x.name);
  const ok = JSON.stringify(gotRanked) === JSON.stringify(exp.ranked)
    && JSON.stringify(gotGated) === JSON.stringify(exp.gated)
    && JSON.stringify(gotUnknown) === JSON.stringify(exp.unknown)
    && r.topCandidate.name === exp.offer
    && r.matchType === exp.match
    && r.recoveredUsd === exp.recovered;
  console.log(`test ${tid}: ranked=${JSON.stringify(gotRanked)} gated=${JSON.stringify(gotGated)} unknown=${JSON.stringify(gotUnknown)} offer=${r.topCandidate.name} match=${r.matchType} recovered=$${r.recoveredUsd} ${ok ? 'OK' : 'MISMATCH'}`);
  if (!ok) { failures++; console.log('  expected:', JSON.stringify(exp)); }
}
if (failures) { console.error(`${failures} OFFLINE CHECK(S) FAILED`); process.exit(1); }
console.log('ALL 5 OFFLINE CHECKS PASS — workflow Code JS matches fixtures');
