#!/usr/bin/env python3
"""Build the AI Appointment Waitlist Filler workflow JSON (n8n 2.47.7).

Pattern source: build-cash-flow-forecaster.py (same stack, live-tested 5/5).
Design: WAITLISTPREVIEW.md for 2026-12-04 — a clinic POSTs a freed slot
(date, time, service, value, cancelled_at) + its waitlist (JSON): wanted
service, available window, can-arrive-by time, days waiting, prior no-shows.
Code scores every entry deterministically out of 100 — service exact 40 /
related 20 / other 0; window fits 30; can arrive within the slot 15; waiting
days capped at 10; reliability +5 / 0 / -10 for 0 / 1 / 2+ prior no-shows.
Hard gates BEFORE ranking: cannot arrive by slot start = ineligible (points
don't save them); blank service or window = excluded + UNKNOWN, never guessed.
Ties break by longest wait. AI writes ONLY the personalised offer draft for
the top-ranked candidate — nobody is messaged automatically, the front desk
sends it. Output: ranked fill list + offer draft. If nobody fits, the report
says so. No money moves. No Gmail/Sheets nodes (VM egress proxy blocks them).
No Form Trigger. Match maths is deterministic Code, NEVER AI arithmetic.
"""
import json
import uuid

STAGED = "/home/hatch/workspace/linkedin/staged/2026-12-04-waitlist-filler"
OUT = STAGED + "/waitlist.json"
WEBHOOK_ID = 'c9d4e5f6-7a8b-4c1d-9e2f-3a4b5c6d7e8f'
WORKFLOW_ID = 'W4itL1stF1ll3r8xQ'


def uid():
    return str(uuid.uuid4())


VALIDATE_JS = r"""const body = $json.body || $json;
const clinic = body.clinic || 'Riverside Dental Clinic';
const slot = body.slot || {};
const waitlist = Array.isArray(body.waitlist) ? body.waitlist : [];
if (!slot.date || !slot.time || !slot.service || !isFinite(Number(slot.value_usd))) {
  throw new Error('Invalid slot: date, time, service and value_usd are all required');
}
if (!/^\d{2}:\d{2}-\d{2}:\d{2}$/.test(slot.time)) {
  throw new Error('Invalid slot.time, expected HH:MM-HH:MM: ' + slot.time);
}
return [{json: {clinic, slot: {date: String(slot.date), time: slot.time, service: String(slot.service), value_usd: Number(slot.value_usd), cancelled_at: slot.cancelled_at || null, notice_minutes: slot.notice_minutes || null, related_services: Array.isArray(slot.related_services) ? slot.related_services : []}, waitlist}}];"""

GATE_JS = r"""const d = $json;
const slot = d.slot;
const slotStart = slot.time.split('-')[0];
function parseTime(s) {
  if (typeof s !== 'string') return null;
  const m = s.match(/^(\d{2}):(\d{2})$/);
  if (!m) return null;
  return (+m[1]) * 60 + (+m[2]);
}
const startMin = parseTime(slotStart);
const eligible = [];
const gatedOut = [];
const unknownEntries = [];
for (const e of d.waitlist) {
  const name = String(e.name || 'Unknown');
  const service = (e.service_wanted || '').toString().trim();
  const window = (e.available_window || '').toString().trim();
  if (!service || !window) {
    unknownEntries.push({name, reason: 'service or time window blank — excluded from ranking, never guessed'});
    continue;
  }
  const arriveMin = parseTime(e.can_arrive_by);
  if (arriveMin === null || arriveMin > startMin) {
    gatedOut.push({name, service_wanted: service, available_window: window, can_arrive_by: e.can_arrive_by || null, days_waiting: Number(e.days_waiting) || 0, prior_no_shows: Number(e.prior_no_shows) || 0, reason: 'cannot arrive by slot start ' + slotStart + ' — ineligible, excluded before ranking'});
    continue;
  }
  eligible.push({name, service_wanted: service, available_window: window, can_arrive_by: e.can_arrive_by, days_waiting: Number(e.days_waiting) || 0, prior_no_shows: Number(e.prior_no_shows) || 0});
}
return [{json: {clinic: d.clinic, slot: d.slot, eligible, gatedOut, unknownEntries}}];"""

SCORE_JS = r"""const d = $json;
const slot = d.slot;
const slotStart = slot.time.split('-')[0];
const slotEnd = slot.time.split('-')[1];
function parseTime(s) {
  if (typeof s !== 'string') return null;
  const m = s.match(/^(\d{2}):(\d{2})$/);
  if (!m) return null;
  return (+m[1]) * 60 + (+m[2]);
}
const startMin = parseTime(slotStart);
const endMin = parseTime(slotEnd);
const related = (slot.related_services || []).map(s => String(s).toLowerCase());
function scoreEntry(e) {
  const wanted = String(e.service_wanted || '').toLowerCase();
  const service = String(slot.service).toLowerCase();
  let servicePts = 0, match = 'other';
  if (wanted === service) { servicePts = 40; match = 'exact'; }
  else if (related.indexOf(wanted) !== -1) { servicePts = 20; match = 'related'; }
  let windowPts = 0;
  const wm = String(e.available_window || '').match(/^(\d{2}):(\d{2})-(\d{2}):(\d{2})$/);
  if (wm) {
    const ws = (+wm[1]) * 60 + (+wm[2]);
    const we = (+wm[3]) * 60 + (+wm[4]);
    if (ws <= startMin && we >= endMin) windowPts = 30;
  }
  const arriveMin = parseTime(e.can_arrive_by);
  const arrivePts = (arriveMin !== null && arriveMin <= endMin) ? 15 : 0;
  const waitPts = Math.min(Math.max(Number(e.days_waiting) || 0, 0), 10);
  const prior = Number(e.prior_no_shows) || 0;
  const relPts = prior === 0 ? 5 : prior === 1 ? 0 : -10;
  const total = servicePts + windowPts + arrivePts + waitPts + relPts;
  return Object.assign({}, e, {match, score: total, breakdown: {service: servicePts, window: windowPts, arrive: arrivePts, waiting: waitPts, reliability: relPts}});
}
const scored = d.eligible.map(scoreEntry);
const gatedScored = d.gatedOut.map(scoreEntry);
return [{json: {clinic: d.clinic, slot: d.slot, scored, gatedOut: gatedScored, unknownEntries: d.unknownEntries}}];"""

RANK_JS = r"""const d = $json;
const ranked = d.scored.slice().sort((a, b) => {
  if (b.score !== a.score) return b.score - a.score;
  return b.days_waiting - a.days_waiting;
});
const top = ranked.length ? ranked[0] : null;
const matchType = !top ? 'NOBODY_FITS' : top.match === 'exact' ? 'EXACT' : 'PARTIAL';
const filled = !!top;
const recoveredUsd = filled ? d.slot.value_usd : 0;
return [{json: {clinic: d.clinic, slot: d.slot, ranked, topCandidate: top, matchType, filled, recoveredUsd, gatedOut: d.gatedOut, unknownEntries: d.unknownEntries}}];"""

PARSE_OFFER_JS = r"""// The AI Agent outputs {output: '<text>'} — recover the draft via the ranked item.
const base = $('Rank + Tie-Break').first().json;
const raw = $json.output;
let draft = '';
if (typeof raw === 'string') draft = raw.trim();
else if (raw && typeof raw === 'object') draft = (raw.draft || raw.text || '').toString().trim();
if (!draft) {
  const t = base.topCandidate;
  draft = 'Hi ' + t.name + ', a ' + base.slot.service + ' slot opened at ' + base.clinic + ' on ' + base.slot.date + ' at ' + base.slot.time + ' ($' + base.slot.value_usd + '). Would you like it? Please reply YES to confirm.';
  if (base.matchType === 'PARTIAL') draft += ' Note: this slot is for ' + base.slot.service + ', not the ' + t.service_wanted + ' you asked for — please confirm it suits you.';
}
const summary = base.matchType === 'EXACT'
  ? base.topCandidate.name + ' (score ' + base.topCandidate.score + '/100) is offered the freed ' + base.slot.service + ' slot first — $' + base.slot.value_usd + ' recovered if they confirm.'
  : base.topCandidate.name + ' (score ' + base.topCandidate.score + '/100) is the best available match, but only PARTIAL — they asked for ' + base.topCandidate.service_wanted + ', not ' + base.slot.service + '. Offer only as an alternative and confirm, never silently repurpose the slot.';
return {json: Object.assign({}, base, {offerDraft: draft, summary})};"""

CLEAN_OFFER_JS = r"""const d = $json;
const summary = 'Nobody on the waitlist fits the freed ' + d.slot.service + ' slot on ' + d.slot.date + ' at ' + d.slot.time + ' — the slot stays open. The front desk should call the waitlist or leave the slot open rather than offer it to the wrong patient.';
return {json: Object.assign({}, d, {offerDraft: null, summary})};"""

BUILD_REPORT_JS = r"""// Report data comes from the Merge node (Parse Offer or Clean Offer).
const d = $('Merge').first().json;
function esc(s) { return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;'); }
const rows = d.ranked.map((r, i) => '<tr><td>' + (i + 1) + '</td><td>' + esc(r.name) + '</td><td>' + esc(r.service_wanted) + '</td><td>' + r.match + '</td><td><b>' + r.score + '</b></td><td>' + r.days_waiting + ' days</td><td>' + r.prior_no_shows + ' prior</td></tr>').join('');
const gatedRows = d.gatedOut.length ? d.gatedOut.map(g => '<li>' + esc(g.name) + ' — would have scored <b>' + g.score + '</b>, but ' + esc(g.reason) + '.</li>').join('') : '<li>None.</li>';
const unknownRows = d.unknownEntries.length ? d.unknownEntries.map(u => '<li>' + esc(u.name) + ' — ' + esc(u.reason) + '.</li>').join('') : '<li>None — every entry had a service and a window.</li>';
const offerBlock = d.offerDraft ? '<h2>Offer draft (front desk sends it — nobody is messaged automatically)</h2><pre>' + esc(d.offerDraft) + '</pre>' : '<h2>Offer draft</h2><p>None — nobody fits, so no offer is drafted.</p>';
const html = '<!DOCTYPE html><html><head><meta charset="utf-8"><title>Waitlist Fill Report</title><style>body{font-family:Arial,sans-serif;margin:32px;color:#222}table{border-collapse:collapse;width:100%}th,td{border:1px solid #ccc;padding:8px;text-align:left}th{background:#f2f2f2}pre{background:#f7f7f7;padding:16px;white-space:pre-wrap}</style></head><body><h1>Waitlist Fill Report — ' + esc(d.clinic) + '</h1><p>Freed slot: <b>' + esc(d.slot.service) + '</b> on ' + d.slot.date + ' at ' + d.slot.time + ' · Value $' + d.slot.value_usd + ' · Cancelled ' + (d.slot.cancelled_at || '—') + ' (' + (d.slot.notice_minutes || '—') + ' min notice) · Match: <b>' + d.matchType + '</b> · Recovered: <b>$' + d.recoveredUsd + '</b></p><p>' + esc(d.summary) + '</p><h2>Ranked waitlist</h2><table><tr><th>#</th><th>Name</th><th>Wants</th><th>Match</th><th>Score /100</th><th>Waiting</th><th>No-shows</th></tr>' + (rows || '<tr><td colspan="7">Nobody fits.</td></tr>') + '</table><h2>Gated out (ineligible before ranking)</h2><ul>' + gatedRows + '</ul><h2>Blank entries (excluded, never guessed)</h2><ul>' + unknownRows + '</ul>' + offerBlock + '<p>Scoring: service exact 40 / related 20 / other 0; window fits 30; can arrive within the slot 15; waiting days capped at 10; reliability +5 / 0 / −10 for 0 / 1 / 2+ prior no-shows. Hard gates: cannot arrive by slot start = ineligible; blank service or window = excluded + UNKNOWN. Ties break by longest wait. Nobody was messaged and no money moves — the front desk sends the offer.</p></body></html>';
return [{json: {html, clinic: d.clinic, slot: d.slot, ranked: d.ranked, topCandidate: d.topCandidate, matchType: d.matchType, filled: d.filled, recoveredUsd: d.recoveredUsd, gatedOut: d.gatedOut, unknownEntries: d.unknownEntries, offerDraft: d.offerDraft, summary: d.summary}}];"""


def code_node(name, js, pos, mode=None):
    params = {"jsCode": js}
    if mode:
        params["mode"] = mode
    return {
        "id": uid(), "name": name, "type": "n8n-nodes-base.code",
        "typeVersion": 2, "position": pos, "parameters": params,
    }


def agent_node(name, text_expr, system_msg, pos):
    return {
        "id": uid(), "name": name, "type": "@n8n/n8n-nodes-langchain.agent",
        "typeVersion": 3.1, "position": pos,
        "parameters": {
            "promptType": "define",
            "text": text_expr,
            "options": {"systemMessage": system_msg},
        },
    }


# NOTE: the prompt asks for PLAIN TEXT only (no JSON) so no literal '}}'
# can ever appear inside the prompt string — n8n's expression parser ends
# the expression at the first '}}'.
OFFER_TEXT = """={{ '<context>You are the front-desk assistant for a dental clinic. A patient just cancelled, freeing one slot. A deterministic checker has already ranked the waitlist — your only job is to write the short offer message for the top-ranked candidate. Nobody is messaged automatically; the front desk sends it.</context>' + '<task>Write the offer message, plain text only, no JSON, no markdown.</task>' + '<input>Clinic: ' + $json.clinic + '. Freed slot: ' + $json.slot.service + ' on ' + $json.slot.date + ' at ' + $json.slot.time + ', value $' + $json.slot.value_usd + '. Top candidate: ' + $json.topCandidate.name + ' (wants ' + $json.topCandidate.service_wanted + ', score ' + $json.topCandidate.score + ' of 100, waiting ' + $json.topCandidate.days_waiting + ' days). Match: ' + $json.matchType + '.</input>' + '<rules>Offer ONLY the freed slot exactly as given — never change the date, time, service or price. If the match is PARTIAL, say clearly the slot is for a different service than the one they asked for and ask them to confirm it suits them. Keep it under 60 words, friendly, one message. Never invent a phone number, an address or a discount. End by asking them to reply YES to confirm.</rules>' }}"""

nodes = [
    {
        "id": uid(), "name": "README Note", "type": "n8n-nodes-base.stickyNote",
        "typeVersion": 1, "position": [0, 0],
        "parameters": {
            "color": 4,
            "content": "## AI Appointment Waitlist Filler (demo clinic, Riverside Dental)\nA patient cancels — the clinic POSTs the freed slot (date, time, service, value) + its waitlist (JSON). Code scores every entry deterministically out of 100: service exact 40 / related 20 / other 0; window fits 30; can arrive within the slot 15; waiting days capped at 10; reliability +5 / 0 / −10 for 0 / 1 / 2+ prior no-shows. Hard gates BEFORE ranking: cannot arrive by slot start = ineligible (points do not save them); blank service or window = excluded + UNKNOWN, never guessed. Ties break by longest wait. AI writes ONLY the personalised offer draft for the top-ranked candidate — nobody is messaged automatically, the front desk sends it. Output: ranked fill list + offer draft. If nobody fits, the report says so. Demo slot — Fri 4 Dec 10:00–11:00 crown prep, $450, cancelled 09:12. No email/sheet step (no Google APIs on this VM).",
            "height": 300, "width": 460,
        },
    },
    {
        "id": uid(), "name": "Cancellation Webhook", "type": "n8n-nodes-base.webhook",
        "typeVersion": 2, "position": [0, 320],
        "notes": "POST the cancellation here (JSON): {clinic, slot: {date: '2026-12-04', time: '10:00-11:00', service: 'crown prep', value_usd: 450, cancelled_at: '09:12', notice_minutes: 48, related_services: ['filling', 'root canal']}, waitlist: [{name, service_wanted, available_window: 'HH:MM-HH:MM', can_arrive_by: 'HH:MM', days_waiting, prior_no_shows}]}.",
        "parameters": {"httpMethod": "POST", "options": {}, "path": "fill", "responseMode": "responseNode"},
        "webhookId": WEBHOOK_ID,
    },
    code_node("Validate Slot", VALIDATE_JS, [260, 320]),
    code_node("Gate Eligibility", GATE_JS, [520, 320]),
    code_node("Score Waitlist", SCORE_JS, [780, 320]),
    code_node("Rank + Tie-Break", RANK_JS, [1040, 320]),
    {
        "id": uid(), "name": "Route Match", "type": "n8n-nodes-base.if",
        "typeVersion": 2.2, "position": [1300, 320],
        "parameters": {
            "conditions": {
                "options": {"caseSensitive": True, "leftValue": "", "typeValidation": "loose", "version": 2},
                "conditions": [{
                    "id": uid(),
                    "leftValue": "={{ $json.filled }}",
                    "rightValue": True,
                    "operator": {"type": "boolean", "operation": "equals"},
                }],
                "combinator": "and",
            },
            "looseTypeValidation": False, "options": {},
        },
    },
    agent_node("Draft Offer", OFFER_TEXT,
               "You are the front-desk assistant for a dental clinic. Return ONLY the offer message text — no JSON, no markdown, no extra commentary.",
               [1560, 160]),
    code_node("Parse Offer", PARSE_OFFER_JS, [1820, 160], mode="runOnceForEachItem"),
    code_node("Clean Offer", CLEAN_OFFER_JS, [1560, 480], mode="runOnceForEachItem"),
    {
        "id": uid(), "name": "Merge", "type": "n8n-nodes-base.merge",
        "typeVersion": 3, "position": [2080, 320],
        "parameters": {"mode": "append", "numberInputs": 2, "options": {}},
    },
    {
        "id": uid(), "name": "Groq Chat Model", "type": "@n8n/n8n-nodes-langchain.lmChatGroq",
        "typeVersion": 1, "position": [2340, 160],
        "parameters": {"model": "openai/gpt-oss-120b", "options": {"temperature": 0.3, "maxTokensToSample": 8000}},
        "credentials": {"groqApi": {"id": "7JX1ltl0qs1xrSEY", "name": "Groq account"}},
    },
    code_node("Build Fill Report", BUILD_REPORT_JS, [2340, 320]),
    {
        "id": uid(), "name": "Respond — Fill Report", "type": "n8n-nodes-base.respondToWebhook",
        "typeVersion": 1.1, "position": [2600, 320],
        "parameters": {
            "respondWith": "text",
            "responseBody": "={{ JSON.stringify($json) }}",
            "options": {"responseHeaders": {"entries": [{"name": "Content-Type", "value": "application/json; charset=utf-8"}]}},
        },
    },
]

connections = {
    "Cancellation Webhook": {"main": [[{"index": 0, "node": "Validate Slot", "type": "main"}]]},
    "Validate Slot": {"main": [[{"index": 0, "node": "Gate Eligibility", "type": "main"}]]},
    "Gate Eligibility": {"main": [[{"index": 0, "node": "Score Waitlist", "type": "main"}]]},
    "Score Waitlist": {"main": [[{"index": 0, "node": "Rank + Tie-Break", "type": "main"}]]},
    "Rank + Tie-Break": {"main": [[{"index": 0, "node": "Route Match", "type": "main"}]]},
    "Route Match": {"main": [
        [{"index": 0, "node": "Draft Offer", "type": "main"}],
        [{"index": 0, "node": "Clean Offer", "type": "main"}],
    ]},
    "Draft Offer": {"main": [[{"index": 0, "node": "Parse Offer", "type": "main"}]]},
    "Parse Offer": {"main": [[{"index": 0, "node": "Merge", "type": "main"}]]},
    "Clean Offer": {"main": [[{"index": 1, "node": "Merge", "type": "main"}]]},
    "Merge": {"main": [[{"index": 0, "node": "Build Fill Report", "type": "main"}]]},
    "Build Fill Report": {"main": [[{"index": 0, "node": "Respond — Fill Report", "type": "main"}]]},
    "Groq Chat Model": {"ai_languageModel": [[
        {"index": 0, "node": "Draft Offer", "type": "ai_languageModel"},
    ]]},
}

wf = {
    "id": WORKFLOW_ID,
    "active": False,
    "connections": connections,
    "name": "AI Appointment Waitlist Filler",
    "nodes": nodes,
    "pinData": {},
    "settings": {"executionOrder": "v1"},
}

with open(OUT, "w") as f:
    json.dump(wf, f, indent=1)

print("wrote", OUT, "nodes:", len(nodes), "webhookId:", WEBHOOK_ID, "workflowId:", WORKFLOW_ID)
