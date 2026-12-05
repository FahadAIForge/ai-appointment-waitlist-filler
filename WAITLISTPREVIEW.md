# PREVIEW — AI Appointment Waitlist Filler (Fri 4 Dec 2026, 21:00 PST = Sat 5 Dec 10:00 PKT)

Prepared 2026-12-03 ~17:00 PST (proactivity research run). Deliver to Fahad TONIGHT
(Thu 3 Dec ~21:01 PST) ONLY AFTER the AI Menu Profitability Analyser post is confirmed
live — do not deliver at midday, tonight's post comes first. Objection window closes
Fri 4 Dec morning build; silence = build Fri morning, test, post on time.

## The pick

**AI Appointment Waitlist Filler — CTA DM "FILL" (verified fresh 2026-12-03: 0 hits
for "FILL" in posts-log; the used-CTA list has no FILL).**

A clinic's patient cancels at 9:12. The chair sits empty till 5 — while a waitlist
of people who wanted that exact slot never gets called, because the front desk is
buried. This workflow fills the gap in minutes: it ranks the waitlist, drafts the
offer, and the desk only has to say yes.

## Concept (trigger / input / output)

- **Trigger:** a cancellation webhook (a slot frees up) — an event trigger, unlike
  the scheduled triggers of Renewal Watcher / Cash Flow Forecaster / Menu Analyser.
- **Input:** the freed slot (date, time, service, value) + the clinic's waitlist
  (JSON): wanted service, available window, can-arrive-by time, days waiting,
  prior no-shows. NO Google Sheets (VM egress proxy blocks Sheets); plain
  Webhook POST JSON.
- **Mechanism:** Code scores every waitlist entry deterministically, out of 100 —
  service match exact 40 / related 20 / other 0; time window fits 30; can arrive
  by slot start 15; waiting days, capped at 10; reliability +5 / 0 / −10 for
  0 / 1 / 2+ prior no-shows. Hard gates BEFORE ranking: cannot arrive by slot
  start = ineligible (points don't save them); a blank service or window =
  excluded + UNKNOWN flag, never guessed. Ties break by longest waiting. AI
  writes ONLY the personalised offer draft for the top-ranked candidate — it
  never invents a score, a time, or a patient, and nobody is messaged
  automatically; the front desk sends it.
- **Output:** a ranked fill list + offer draft, with the recovered slot value
  ($450 in the demo) stated. If nobody fits, the report says so — an empty
  slot is reported, never filled with a wrong patient.
- **Firsts:** first cancellation-triggered workflow; first waitlist / slot-filling
  problem; first deterministic 100-point match score with hard eligibility gates.

## Distinctness check (vs all used projects)

Used, never repeat: Router, Chaser, Booker, Triage, Order-Taker, Hiring-Screener,
Quote-Estimator, Warranty-Checker, Review-Reply, Stock-Reorder (dropped),
Invoice-Auditor, Rota-Builder, Waste-Saver, Price-Watcher, Route-Optimizer,
Payroll-Checker, Renewal-Watcher, Cash-Flow-Forecaster, Menu-Profitability
(tonight). Closest neighbours: (1) Appointment Booker — BOOKS a new appointment
from a request; this FILLS a freed slot from a waitlist after a cancellation,
opposite direction, different trigger. (2) Rota Builder — schedules STAFF shifts;
this matches PATIENTS to a freed slot, no staff, no shifts. (3) Price Watcher —
also reacts to a change, but fetches an external page; this ranks an internal
waitlist, no external fetch. (4) The Oct 20 old-skill angle was no-show REMINDERS
— this is not a reminder; it recovers the slot AFTER the cancellation. Distinct
on all three axes: trigger (cancellation webhook), input (freed slot + waitlist),
output (ranked fill list + offer draft, nobody messaged).

## Hook + stats (verified 2026-12-03)

Hook: "A patient cancelled at 9:12. That chair sat empty till 5 — while 14 people
were waiting for a slot."

- **USE (primary source):** Dantas et al., systematic review of 105 studies,
  Health Policy 2018 (sciencedirect.com/science/article/pii/S0168851018300459):
  the average no-show rate across all specialties is "of the order of **23%**".
  Frame as the average across 105 studies worldwide — NOT a rate for any one
  clinic; rates vary widely by setting.
- **USE (contrast, industry benchmark):** MGMA Stat / DataDive: US single-specialty
  medical groups reported **5–7%** no-shows, 6.81% in 2023 (via Recupra/Pabau
  summaries of MGMA data). Use ONLY as the contrast — a well-run US group sits
  near 7%, the worldwide average is ~23% — so the size of the leak depends on
  the setting, and the workflow's own maths never depends on either number.
- **USE (primary source):** Robotham et al., BMJ Open 2016, systematic review +
  meta-analysis, 21 studies, 16,076 patients (pmc.ncbi.nlm.nih.gov/articles/
  PMC5093388/): patients who got text notifications no-showed **15% vs 21%**
  without (risk ratio 0.75) — 25% less likely to no-show; attendance 67% vs 54%.
  Frame as healthcare trials, mostly non-US, direction of effect — not a promise.
  This is the supporting stat only; the lead stat is the 23% average.
- **DO NOT USE:** vendor "leakage $70K–$220K/year" figures from clinic-marketing
  blogs (EnterpriseDNA/Curogram) — illustrative maths from vendors, not
  benchmarks. The post's only money figure is the demo slot itself: $450.
- **Framing guard:** no-show rate is NOT cancellation rate, and neither is a
  fill rate. The workflow does not claim to cut no-shows — it recovers the slot
  AFTER one happens. Say that plainly.

## Test fixtures (waitlist-tests.json — all 5 recomputed in Python 2026-12-03, every score matches)

Demo business: Riverside Dental Clinic. Freed slot Fri 4 Dec 10:00–11:00, crown
prep, $450, cancelled 09:12 (48 min notice).
- **A** Full waitlist — Sara 99 (exact, fits, can arrive, 9 days, 0 prior) offered
  first; Bilal 89; Ayesha 80; Zain 52. Omar scores 81 on points but CANNOT arrive
  by 10:00 — gated out, ineligible, excluded before ranking. Filled → $450 recovered.
- **B** No exact match — best is Ayesha 80 (related: filling, not crown prep),
  flagged PARTIAL — offer only as an alternative and confirm, never silently
  repurpose the slot.
- **C** Top candidate cannot arrive — Sara gated out, Bilal (89) offered first.
- **D** Blank entry — Danish, service + window blank: excluded + UNKNOWN flag, never guessed.
- **E** Tie 94–94 — Hina (9 days waiting, 1 prior: 40+30+15+9+0) vs Maryam
  (4 days, 0 prior: 40+30+15+4+5); Hina offered first on longest wait.

## Workflow sketch (~12 nodes + sticky)

Cancellation Webhook POST /fill (slot + waitlist JSON — NOT Google Sheets) →
Validate Slot → Gate Eligibility (can-arrive + known service/window; UNKNOWN
flag) → Score Waitlist (Code, 100-point, deterministic) → Rank + Tie-Break
(Code) → Route: Exact Match / Partial / Nobody Fits → Draft Offer (AI/Groq,
top candidate only) → Build Fill Report → Respond. No message sent, no money moves.

## Build-run notes

- Build from this preview + waitlist-tests.json; run all 5 live tests and use
  ACTUAL results only in the post text.
- Single wide 1080-height white/light screenshot only, NO close-ups.
- Publish Fri 4 Dec 21:00 PST (= Sat 5 Dec 10:00 PKT) with CTA DM "FILL".
- Same-day public FahadAIForge repo ai-appointment-waitlist-filler (GitHub
  sign-in always Continue with Google, ff9559644@gmail.com — never the password form).
- No dual-source (ChatGPT + Claude) ideation for this pick — do not claim it.
- Staged: ~/workspace/linkedin/staged/2026-12-04-waitlist-filler/WAITLISTPREVIEW.md
  + waitlist-tests.json. Never repeat any used project listed above.
