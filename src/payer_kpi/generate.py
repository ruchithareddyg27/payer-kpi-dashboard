"""Synthetic health-plan data: Jan 2025 through the Nov 2026 cutoff.

Writes Parquet files to ``data/raw``: members, eligibility (coverage spans), providers, claims, claim_lines.

Built-in patterns, so the KPIs have something real to find:

* **Cost trend**: unit costs rise about 0.5% a month (≈6% a year)
* **Seasonality**: more visits in Jan to Mar (flu season), fewer in Jul and Aug
* **Plan mix**: Medicare Advantage (MCR-ADV) members use about 1.7x the services of commercial members
* **Open enrollment**: about 8% of members switch plans on 1 Jan 2026
* **Prior-auth rule**: from Mar 2026, MRI and CT without prior authorization are denied (reason CO-197);
  the denial rate jumps, then falls as providers adapt
* **Payment slowdown**: in Sep and Oct 2025 claims take about twice as long to pay (an adjudication backlog)
* **Claims run-out**: only claims received by 30 Nov 2026 are in the extract, so recent months are incomplete
"""

from __future__ import annotations

import math
import random
from datetime import date, timedelta
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

START, CUTOFF = date(2025, 1, 1), date(2026, 11, 30)
PLANS = {"HMO-GOLD": 1.0, "PPO-SILVER": 0.95, "EPO-BRONZE": 0.85, "MCR-ADV": 1.7}
SPECIALTIES = {
    "Family Medicine": (["99213", "99214", "99203", "36415", "85025"], 0.34),
    "Internal Medicine": (["99214", "99215", "80053", "36415"], 0.18),
    "Pediatrics": (["99392", "99213", "90460"], 0.10),
    "Cardiology": (["93000", "93306", "99214"], 0.08),
    "Orthopedics": (["99204", "20610", "73721"], 0.08),
    "Radiology": (["71046", "70553", "73721", "71250", "76700"], 0.12),
    "Emergency Medicine": (["99284", "99285"], 0.10),
}
CPT_COST = {"99213": 105, "99214": 150, "99215": 210, "99203": 130, "99204": 200, "99392": 140, "36415": 9,
            "85025": 14, "80053": 18, "90460": 30, "93000": 28, "93306": 290, "20610": 95, "73721": 480,
            "71046": 55, "70553": 820, "71250": 360, "76700": 190, "99284": 420, "99285": 640}
ADVANCED_IMAGING = {"70553", "73721", "71250"}
DENIAL_REASONS = [("CO-16", "Missing or invalid information", 0.40), ("CO-50", "Not medically necessary", 0.20),
                  ("CO-29", "Timely filing limit expired", 0.10), ("CO-4", "Modifier inconsistent", 0.15),
                  ("CO-18", "Duplicate claim", 0.15)]
STATES = ["DE", "PA", "NJ", "MD"]


def months(start: date, end: date):
    d = start
    while d <= end:
        yield d
        d = (d.replace(day=28) + timedelta(days=4)).replace(day=1)


def poisson(rng: random.Random, lam: float) -> int:
    limit, k, p = math.exp(-lam), 0, 1.0
    while True:
        p *= rng.random()
        if p <= limit:
            return k
        k += 1


def generate(out: Path, n_members: int = 6000, seed: int = 2026) -> dict[str, int]:
    rng = random.Random(seed)
    out.mkdir(parents=True, exist_ok=True)

    # -------------------------------------------------------------------- providers
    providers = []
    specialties = list(SPECIALTIES)
    weights = [SPECIALTIES[s][1] for s in specialties]
    for i in range(320):
        specialty = rng.choices(specialties, weights)[0]
        providers.append({"npi": str(1_300_000_000 + i * 7919), "provider_name": f"Provider {i:03d}",
                          "specialty": specialty, "state": rng.choice(STATES)})
    by_specialty = {s: [p["npi"] for p in providers if p["specialty"] == s] for s in specialties}

    # -------------------------------------------------------------------- members + eligibility spans
    members, spans = [], []
    next_id = 200_001

    def new_member(join: date) -> str:
        nonlocal next_id
        mid = f"M{next_id}"
        next_id += 1
        plan = rng.choices(list(PLANS), [0.30, 0.30, 0.20, 0.20])[0]
        age = rng.randint(66, 90) if plan == "MCR-ADV" else rng.randint(0, 64)
        members.append({"member_id": mid, "date_of_birth": date(join.year - age, rng.randint(1, 12), 15),
                        "gender": rng.choice("FM"), "state": rng.choice(STATES)})
        spans.append({"member_id": mid, "plan_code": plan, "coverage_start": join, "coverage_end": None})
        return mid

    for _ in range(n_members):
        new_member(START)

    for m in list(months(START, CUTOFF))[1:]:
        active = [s for s in spans if s["coverage_end"] is None]
        for s in rng.sample(active, k=int(len(active) * 0.01)):            # ~1% monthly churn
            s["coverage_end"] = m - timedelta(days=1)
        for _ in range(int(len(active) * 0.015)):                           # ~1.5% monthly growth
            new_member(m)
        if m == date(2026, 1, 1):                                           # open enrollment switches
            active = [s for s in spans if s["coverage_end"] is None and s["plan_code"] != "MCR-ADV"]
            for s in rng.sample(active, k=int(len(active) * 0.08)):
                s["coverage_end"] = m - timedelta(days=1)
                new_plan = rng.choice([p for p in PLANS if p not in (s["plan_code"], "MCR-ADV")])
                spans.append({"member_id": s["member_id"], "plan_code": new_plan, "coverage_start": m,
                              "coverage_end": None})

    # -------------------------------------------------------------------- claims
    claims, lines = [], []
    claim_no = 70_000_000
    for m in months(START, CUTOFF):
        month_end = (m.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
        season = {1: 1.15, 2: 1.15, 3: 1.10, 7: 0.92, 8: 0.92}.get(m.month, 1.0)
        trend = 1.005 ** ((m.year - START.year) * 12 + m.month - 1)
        months_since_rule = (m.year - 2026) * 12 + m.month - 3
        for s in spans:
            if s["coverage_start"] > m or (s["coverage_end"] and s["coverage_end"] < month_end):
                continue
            for _ in range(poisson(rng, 0.42 * PLANS[s["plan_code"]] * season)):
                claim_no += 1
                service = m + timedelta(days=rng.randrange((month_end - m).days + 1))
                received = service + timedelta(days=max(1, int(rng.gammavariate(2.0, 4.0))))
                if received > CUTOFF:
                    continue                                                 # not received yet: run-out
                specialty = rng.choices(specialties, weights)[0]
                codes = rng.sample(SPECIALTIES[specialty][0], k=rng.randint(1, min(3, len(SPECIALTIES[specialty][0]))))
                billed = allowed = 0.0
                for n, code in enumerate(codes, start=1):
                    units = 1 if code not in ("36415", "85025") else rng.randint(1, 2)
                    line_allowed = round(CPT_COST[code] * units * trend * rng.uniform(0.85, 1.2), 2)
                    allowed += line_allowed
                    billed += round(line_allowed * rng.uniform(1.6, 2.4), 2)
                    lines.append({"claim_id": f"C{claim_no}", "line_no": n, "cpt_code": code, "units": units,
                                  "allowed_amount": line_allowed})

                denial = None
                needs_auth = bool(ADVANCED_IMAGING.intersection(codes))
                if needs_auth and months_since_rule >= 0:
                    p_auth_denial = max(0.12, 0.45 - 0.06 * months_since_rule)
                    if rng.random() < p_auth_denial:
                        denial = ("CO-197", "Prior authorization absent")
                if denial is None and rng.random() < 0.055:
                    code, desc, _ = rng.choices(DENIAL_REASONS, [w for *_, w in DENIAL_REASONS])[0]
                    denial = (code, desc)

                backlog = 2.1 if date(2025, 9, 1) <= received <= date(2025, 10, 31) else 1.0
                decided = received + timedelta(days=int(rng.gammavariate(2.2, 5.0) * backlog))
                status = "pending" if decided > CUTOFF else ("denied" if denial else "paid")
                claims.append({
                    "claim_id": f"C{claim_no}", "member_id": s["member_id"], "npi": rng.choice(by_specialty[specialty]),
                    "plan_code": s["plan_code"], "service_date": service, "received_date": received,
                    "adjudicated_date": decided if status != "pending" else None, "status": status,
                    "denial_code": denial[0] if status == "denied" else None,
                    "denial_reason": denial[1] if status == "denied" else None,
                    "billed_amount": round(billed, 2), "allowed_amount": round(allowed, 2),
                    "paid_amount": round(allowed * rng.uniform(0.78, 0.92), 2) if status == "paid" else 0.0})

    for name, rows in {"providers": providers, "members": members, "eligibility": spans, "claims": claims,
                       "claim_lines": lines}.items():
        pq.write_table(pa.Table.from_pylist(rows), out / f"{name}.parquet")
    return {"members": len(members), "eligibility_spans": len(spans), "providers": len(providers),
            "claims": len(claims), "claim_lines": len(lines)}
