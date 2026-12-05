# AI Appointment Waitlist Filler

A patient cancels at 9:12. That chair sits empty till 5 — while a waitlist of
people who wanted that exact slot never gets called, because the front desk is
buried. This n8n workflow fills the gap in minutes: it ranks the waitlist,
drafts the offer, and the desk only has to say yes.

## What it does

A clinic POSTs the freed slot (date, time, service, value) plus its waitlist
(JSON): wanted service, available window, can-arrive-by time, days waiting,
prior no-shows. The workflow:

1. **Validates the slot** — date, time, service and value are all required.
2. **Gates eligibility first** — someone who cannot arrive by the slot start
   is ineligible (points don't save them); a blank service or window is
   excluded and flagged UNKNOWN, never guessed.
3. **Scores every eligible entry deterministically out of 100** (Code, never
   AI arithmetic) — service exact 40 / related 20 / other 0; time window
   fits 30; can arrive within the slot 15; waiting days capped at 10;
   reliability +5 / 0 / −10 for 0 / 1 / 2+ prior no-shows.
4. **Ranks with a tie-break** — longest wait wins.
5. **AI writes only the personalised offer draft** (Groq) for the top-ranked
   candidate — it never invents a score, a time, or a patient.
6. **Outputs a ranked fill list + offer draft** as a dated report (HTML + JSON).
   If nobody fits, the report says so. Nobody is messaged automatically —
   the front desk sends the offer. No money moves.

## Workflow

14 nodes (13 + sticky note): Cancellation Webhook → Validate Slot →
Gate Eligibility → Score Waitlist → Rank + Tie-Break → Route Match →
Draft Offer (AI/Groq) → Parse Offer → Merge → Build Fill Report → Respond,
plus a Clean Offer branch for the nobody-fits case and a Groq Chat Model
node (`openai/gpt-oss-120b`).

No Gmail/Sheets nodes (the VM's egress proxy blocks Google APIs).

## Live tests — 5/5 PASS

Demo clinic (Riverside Dental), freed slot Fri 4 Dec 2026, 10:00–11:00 crown
prep, $450, cancelled 09:12, public webhook. Full results in
`waitlist-TESTS.md`.

| Test | Waitlist | Result |
| --- | --- | --- |
| A | Full waitlist | Sara **99** offered first (Bilal 89, Ayesha 80, Zain 52). Omar scored 81 but cannot arrive by 10:00 — gated out. **$450 recovered** |
| B | No exact match | Ayesha **80** top, flagged **PARTIAL** — she wants a filling, not a crown prep. Offer only as an alternative and confirm |
| C | Top candidate cannot arrive | Sara gated out (would have scored 99), Bilal **89** offered first |
| D | Blank entry | Danish (blank service + window) excluded + **UNKNOWN** flag, never guessed. Sara 99 offered first |
| E | Tie 94–94 | Hina (9 days waiting) offered first over Maryam (4 days) on longest wait |

## Why it matters

- Dantas et al., systematic review of 105 studies (Health Policy, 2018): the
  average no-show rate across all specialties is around **23%** — a worldwide
  average, not any one clinic's rate.
- MGMA: well-run US single-specialty groups report **5–7%** no-shows — the
  size of the leak depends on the setting.
- Robotham et al. (BMJ Open, 2016): patients who got text notifications
  no-showed **15% vs 21%** without. Reminders help — but this workflow is
  not a reminder; it recovers the slot after a cancellation happens.

No-show rate is not cancellation rate, and neither is a fill rate. This
workflow does not claim to cut no-shows — it fills the chair after one
happens. The only money figure is the demo slot itself: $450.

## Files

- `waitlist.json` — the n8n workflow (import with `n8n import:workflow`)
- `build-waitlist-filler.py` — builds `waitlist.json`
- `gen-tests.py` — generates the 5 test payloads from `waitlist-tests.json` and
  re-verifies every expected score independently in Python
- `test-logic.js` — runs the workflow's own deterministic Code JS offline in Node
  against all 5 fixtures
- `run-waitlist-tests.sh` — live tests B–E against the public webhook (75s apart)
- `waitlist-TESTS.md` — full live-test results
- `post-text-waitlist.txt` — the LinkedIn post text
- `tests/` — 5 test payloads + 5 live responses

## LinkedIn

Posted Fri 4 Dec 2026, 21:00 PST. DM **"FILL"** for a walkthrough.
