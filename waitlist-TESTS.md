# AI Appointment Waitlist Filler — Live Tests

Workflow: **AI Appointment Waitlist Filler** (`W4itL1stF1ll3r8xQ`)
Webhook: POST `https://chuck-jumbo-compress.ngrok-free.dev/webhook/fill`
Demo business: **Riverside Dental Clinic**. Freed slot (fixed in every payload):
Fri **2026-12-04, 10:00–11:00, crown prep, $450, cancelled 09:12**
(48 min notice). Scoring is deterministic Code, never AI arithmetic:
service exact 40 / related 20 / other 0; window fits 30; can arrive within
the slot 15; waiting days capped at 10; reliability +5 / 0 / −10 for 0 / 1 /
2+ prior no-shows. Hard gates BEFORE ranking: cannot arrive by slot start =
ineligible (points don't save them); blank service or window = excluded +
UNKNOWN, never guessed. Ties break by longest wait. AI writes ONLY the
personalised offer draft for the top candidate — nobody is messaged
automatically. Groq calls spaced 75s apart.

Fixtures: `waitlist-tests.json` (re-verified independently in Python + by
running the workflow's own Code JS offline in Node before import). Payloads:
`tests/test-{a..e}.json`. Responses: `tests/test-{a..e}.response.json`.

## A — full waitlist, Sara offered first, $450 recovered — PASS
- Input: Sara (crown prep, 9 days, 0 prior), Bilal (crown prep, 4 days,
  1 prior), Ayesha (filling, 10 days, 0 prior), Zain (cleaning, 7 days,
  1 prior), Omar (crown prep, 6 days, 2 prior, cannot arrive by 10:00).
- Live result (HTTP 200, 4.36s): ranked **Sara 99, Bilal 89, Ayesha 80,
  Zain 52**. Omar scored **81** on points but was gated out before ranking
  (cannot arrive by 10:00). Match EXACT, recovered **$450**.
- AI (real Groq call): "Hi Sara, a crown prep slot opened at Riverside
  Dental Clinic on 2026-12-04 from 10:00–11:00 (value $450). Please reply
  YES to confirm."

## B — no exact match, best is PARTIAL — PASS
- Input: Ayesha (filling, 10 days, 0 prior), Zain (cleaning, 7 days, 1 prior).
- Live result (HTTP 200, 2.11s): ranked **Ayesha 80, Zain 52**. Match
  **PARTIAL** — Ayesha wants a filling, not a crown prep. Recovered $450
  if she confirms the different service.
- AI (real Groq call): correctly noted the slot is for a different service
  than the one she asked for and asked her to confirm it works for her.

## C — top candidate cannot arrive, next best offered first — PASS
- Input: Sara (crown prep, cannot arrive until 10:45), Bilal (89), Ayesha (80).
- Live result (HTTP 200, 2.56s): ranked **Bilal 89, Ayesha 80**. Sara
  gated out (would have scored 99). Match EXACT, recovered **$450**.
- AI (real Groq call): offer draft addressed to Bilal for the crown prep slot.

## D — blank entry excluded + UNKNOWN — PASS
- Input: Danish (service and time window blank), Sara (99), Bilal (89).
- Live result (HTTP 200, 2.43s): ranked **Sara 99, Bilal 89**. Danish
  excluded from ranking and flagged UNKNOWN — his service and window were
  never guessed. Match EXACT, recovered **$450**.
- AI (real Groq call): offer draft addressed to Sara.

## E — tie 94–94 broken by longest wait — PASS
- Input: Hina (crown prep, 9 days, 1 prior: 40+30+15+9+0 = 94), Maryam
  (crown prep, 4 days, 0 prior: 40+30+15+4+5 = 94), Ayesha (80).
- Live result (HTTP 200, 2.28s): ranked **Hina 94, Maryam 94, Ayesha 80**.
  Hina offered first on longest wait (9 days vs 4). Match EXACT, recovered
  **$450**.
- AI (real Groq call): offer draft addressed to Hina.

## Summary
5/5 live tests PASS on the public webhook (Fri 4 Dec 2026, 16:10–16:15 PST).
Every score, ranking, gate and flag matches the fixtures exactly. Offer
drafts came from real Groq calls (all 5 tests); the AI never invented a
score, a time or a patient. No Gmail/Sheets nodes. Nobody messaged, no
money moves.

## Build notes (for the next run)
- The 15 arrival points are awarded when the candidate can arrive WITHIN the
  slot window (can_arrive_by <= slot end, 11:00); the hard gate separately
  requires arrival BY THE SLOT START (10:00). That is why a gated-out entry
  can still show its full points: Omar 40+30+15+6−10 = 81, Sara-late
  40+30+15+9+5 = 99 — "points don't save them", the gate always wins.
  The first Python recompute scored gated-out entries without the 15 (Omar
  66, Sara-late 84) and disagreed with the preview's own numbers; the rule
  above was fixed in gen-tests.py and the workflow, and both now match the
  preview exactly (Omar 81, Sara-late 99).
- The AI prompt asks for PLAIN TEXT only (no JSON), so no literal `}}` can
  appear inside the prompt string — n8n's expression parser ends the
  expression at the first `}}`. Parse Offer has a deterministic fallback
  draft built from computed data only, used if the AI returns nothing.
- `n8n import:workflow` with an `id` in the JSON updates that workflow in
  place (new version); without an `id` it creates a duplicate. The import
  wipes the workflow's `webhook_entity` row and deactivates it — re-insert
  the row and re-activate after every import, then restart n8n (repair.sh)
  and verify the row survived.
