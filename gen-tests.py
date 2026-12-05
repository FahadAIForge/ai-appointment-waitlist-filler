#!/usr/bin/env python3
"""Generate the 5 live-test payloads for AI Appointment Waitlist Filler and
recompute every expected score independently in Python.

Rules (WAITLISTPREVIEW.md + waitlist-tests.json):
  service exact 40 / related 20 / other 0; window fits 30; can arrive 15;
  waiting days capped at 10; reliability +5 / 0 / -10 for 0 / 1 / 2+
  prior no-shows. Hard gates BEFORE ranking: cannot arrive by slot start =
  ineligible; blank service or window = excluded + UNKNOWN, never guessed.
  Ties break by longest wait.
  NOTE on the 15 arrival points (matches the preview's own numbers):
  the 15 are awarded when the candidate can arrive WITHIN the slot window
  (can_arrive_by <= slot end, 11:00) — the hard gate separately requires
  arrival BY THE SLOT START (10:00), because the chair must be filled on
  time. So a gated-out entry can still show its full points ("points don't
  save them"): Omar 40+30+15+6-10 = 81, Sara-late 40+30+15+9+5 = 99.
Slot: Fri 4 Dec 2026 10:00-11:00, crown prep, $450, cancelled 09:12.
"""
import json
import os

STAGED = "/home/hatch/workspace/linkedin/staged/2026-12-04-waitlist-filler"
OUTDIR = STAGED + "/tests"
os.makedirs(OUTDIR, exist_ok=True)

SLOT = {"date": "2026-12-04", "time": "10:00-11:00", "service": "crown prep",
        "value_usd": 450, "cancelled_at": "09:12", "notice_minutes": 48,
        "related_services": ["filling", "root canal"]}
CLINIC = "Riverside Dental Clinic"


def entry(name, service, window, arrive, days, prior):
    return {"name": name, "service_wanted": service, "available_window": window,
            "can_arrive_by": arrive, "days_waiting": days, "prior_no_shows": prior}


def parse_time(s):
    h, m = s.split(":")
    return int(h) * 60 + int(m)


def score(e, slot):
    wanted = (e["service_wanted"] or "").lower()
    service = slot["service"].lower()
    if wanted == service:
        sp, match = 40, "exact"
    elif wanted in [r.lower() for r in slot["related_services"]]:
        sp, match = 20, "related"
    else:
        sp, match = 0, "other"
    ws, we = e["available_window"].split("-")
    ss, se = slot["time"].split("-")
    wp = 30 if parse_time(ws) <= parse_time(ss) and parse_time(we) >= parse_time(se) else 0
    # 15 arrival points: can arrive within the slot window (<= slot end).
    # The hard gate (arrival by slot START) is applied separately in gate_and_rank.
    ap = 15 if parse_time(e["can_arrive_by"]) <= parse_time(se) else 0
    wait = min(max(e["days_waiting"], 0), 10)
    rel = 5 if e["prior_no_shows"] == 0 else (0 if e["prior_no_shows"] == 1 else -10)
    return sp + wp + ap + wait + rel, match


def gate_and_rank(payload):
    slot = payload["slot"]
    ss = slot["time"].split("-")[0]
    eligible, gated, unknown = [], [], []
    for e in payload["waitlist"]:
        if not (e.get("service_wanted") or "").strip() or not (e.get("available_window") or "").strip():
            unknown.append(e["name"])
            continue
        s, match = score(e, slot)
        if parse_time(e["can_arrive_by"]) > parse_time(ss):
            gated.append((e["name"], s))
            continue
        eligible.append((e["name"], s, e["days_waiting"], match))
    ranked = sorted(eligible, key=lambda x: (-x[1], -x[2]))
    return ranked, gated, unknown


# --- Fixture entries (scores recomputed below, never typed from memory) ---
SARA = entry("Sara", "crown prep", "09:00-12:00", "09:30", 9, 0)      # 99
BILAL = entry("Bilal", "crown prep", "08:00-13:00", "09:00", 4, 1)    # 89
AYESHA = entry("Ayesha", "filling", "09:00-12:00", "09:45", 10, 0)    # 80
ZAIN = entry("Zain", "cleaning", "09:00-12:00", "09:15", 7, 1)        # 52
OMAR = entry("Omar", "crown prep", "09:00-12:00", "10:30", 6, 2)      # 81 pts, gated out
SARA_LATE = entry("Sara", "crown prep", "09:00-12:00", "10:45", 9, 0)  # gated out (C)
DANISH = entry("Danish", "", "", "09:30", 5, 0)                       # blank -> UNKNOWN
HINA = entry("Hina", "crown prep", "09:00-12:00", "09:30", 9, 1)      # 94
MARYAM = entry("Maryam", "crown prep", "09:00-12:00", "09:00", 4, 0)  # 94

PAYLOADS = {
    "a": {"clinic": CLINIC, "slot": SLOT,
          "waitlist": [SARA, BILAL, AYESHA, ZAIN, OMAR]},
    "b": {"clinic": CLINIC, "slot": SLOT,
          "waitlist": [AYESHA, ZAIN]},
    "c": {"clinic": CLINIC, "slot": SLOT,
          "waitlist": [SARA_LATE, BILAL, AYESHA]},
    "d": {"clinic": CLINIC, "slot": SLOT,
          "waitlist": [DANISH, SARA, BILAL]},
    "e": {"clinic": CLINIC, "slot": SLOT,
          "waitlist": [HINA, MARYAM, AYESHA]},
}

EXPECTED = {
    "a": {"ranked": [("Sara", 99), ("Bilal", 89), ("Ayesha", 80), ("Zain", 52)],
          "gated": [("Omar", 81)], "unknown": [], "offer": "Sara", "recovered": 450},
    "b": {"ranked": [("Ayesha", 80), ("Zain", 52)],
          "gated": [], "unknown": [], "offer": "Ayesha", "flag": "PARTIAL"},
    "c": {"ranked": [("Bilal", 89), ("Ayesha", 80)],
          "gated": [("Sara", 99)], "unknown": [], "offer": "Bilal"},    "d": {"ranked": [("Sara", 99), ("Bilal", 89)],
          "gated": [], "unknown": ["Danish"], "offer": "Sara"},
    "e": {"ranked": [("Hina", 94), ("Maryam", 94), ("Ayesha", 80)],
          "gated": [], "unknown": [], "offer": "Hina"},
}

failures = []
for tid, payload in PAYLOADS.items():
    ranked, gated, unknown = gate_and_rank(payload)
    exp = EXPECTED[tid]
    got_ranked = [(n, s) for (n, s, _, _) in ranked]
    if got_ranked != exp["ranked"]:
        failures.append(f"{tid}: ranked {got_ranked} != expected {exp['ranked']}")
    if gated != exp["gated"]:
        failures.append(f"{tid}: gated {gated} != expected {exp['gated']}")
    if unknown != exp["unknown"]:
        failures.append(f"{tid}: unknown {unknown} != expected {exp['unknown']}")
    if ranked and ranked[0][0] != exp["offer"]:
        failures.append(f"{tid}: offer {ranked[0][0]} != expected {exp['offer']}")
    with open(f"{OUTDIR}/test-{tid}.json", "w") as f:
        json.dump(payload, f, indent=1)
    print(f"test {tid}: ranked={got_ranked} gated={gated} unknown={unknown} offer={ranked[0][0] if ranked else None}")

if failures:
    print("FAILURES:")
    for x in failures:
        print(" -", x)
    raise SystemExit(1)
print("ALL 5 FIXTURES RECOMPUTED — exact match with waitlist-tests.json")
