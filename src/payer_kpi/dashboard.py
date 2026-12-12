"""Builds docs/index.html from the dbt KPI tables (served by GitHub Pages).

The page is static: data is embedded as JSON and charts are drawn with Chart.js, so there is no server.
Every number on the page comes from a ``kpi.*`` table; the headline is written from the data too.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import duckdb

PLAN_COLORS = {"MCR-ADV": "#b45309", "HMO-GOLD": "#1d4ed8", "PPO-SILVER": "#0f766e", "EPO-BRONZE": "#7c3aed"}


def _rows(con, sql: str) -> list[dict]:
    rel = con.sql(sql)
    cols = rel.columns
    return [dict(zip(cols, r, strict=True)) for r in rel.fetchall()]


def _jsonable(value):
    if isinstance(value, date):
        return value.isoformat()
    if hasattr(value, "__float__") and not isinstance(value, (int, float, bool)):
        return float(value)
    return value


def collect(db_path: Path) -> dict:
    con = duckdb.connect(str(db_path), read_only=True)
    monthly = _rows(con, "select * from kpi.kpi_monthly order by month")
    by_plan = _rows(con, "select * from kpi.kpi_monthly_by_plan order by month, plan_code")
    denials = _rows(con, """
        select month,
               sum(claims) filter (where outcome = 'CO-197')                       as prior_auth,
               sum(claims) filter (where outcome not in ('CO-197', 'PAID'))        as other_denials,
               sum(claims)                                                          as adjudicated
        from kpi.kpi_denials group by month order by month""")
    turnaround = _rows(con, "select * from kpi.kpi_turnaround order by month")
    specialty = _rows(con, "select * from kpi.kpi_specialty order by allowed desc")
    reasons = _rows(con, """
        select outcome as code, any_value(reason) as reason, sum(claims) as claims
        from kpi.kpi_denials where outcome <> 'PAID'
          and month >= (select max(month) - interval 11 month from kpi.kpi_turnaround)
        group by 1 order by 3 desc""")
    con.close()
    clean = lambda rows: [{k: _jsonable(v) for k, v in r.items()} for r in rows]  # noqa: E731
    return {"monthly": clean(monthly), "by_plan": clean(by_plan), "denials": clean(denials),
            "turnaround": clean(turnaround), "specialty": clean(specialty), "reasons": clean(reasons)}


def _label(iso: str) -> str:
    return date.fromisoformat(iso).strftime("%b %Y")


def narrative(data: dict) -> dict[str, str]:
    """Headline and chart captions, written from the numbers so the text can never drift from the charts."""
    complete = [m for m in data["monthly"] if m["is_complete"]]
    latest = complete[-1]
    year_ago = next((m for m in complete if m["month"] == f"{int(latest['month'][:4]) - 1}{latest['month'][4:]}"), None)

    decided = [d for d in data["denials"] if d["month"] <= latest["month"]]
    auth = [(d["month"], (d["prior_auth"] or 0) / d["adjudicated"]) for d in decided]
    peak_month, peak = max(auth, key=lambda x: x[1])
    now = auth[-1][1]
    first_auth = next(m for m, share in auth if share > 0)

    slow = min((t for t in data["turnaround"] if t["month"] <= latest["month"]), key=lambda t: t["within_30_days"])
    late_share = 1 - slow["within_30_days"]

    plans = {}
    for r in data["by_plan"]:
        if r["is_complete"]:
            plans.setdefault(r["plan_code"], []).append(r["allowed_pmpm"])
    avg = {k: sum(v) / len(v) for k, v in plans.items()}
    top_plan = max(avg, key=avg.get)
    others = sum(v for k, v in avg.items() if k != top_plan) / (len(avg) - 1)

    spec = data["specialty"]
    biggest, most_denied = spec[0], max(spec, key=lambda s: s["denial_rate"])
    yoy = latest["allowed_pmpm"] / year_ago["allowed_pmpm"] - 1 if year_ago else None

    return {
        "title": (f"Prior-auth denials for MRI and CT peaked at {peak:.1%} of all decisions in {_label(peak_month)} "
                  f"and are down to {now:.1%}"),
        "subtitle": (f"Allowed cost is ${latest['allowed_pmpm']:.0f} per member per month in {latest['month_label']}"
                     + (f", {yoy:+.1%} on a year earlier." if yoy is not None else ".")),
        "pmpm_note": (f"{top_plan} members cost {avg[top_plan] / others:.1f}× the other plans on average; "
                      "every plan rises each winter with flu season."),
        "denial_note": (f"Prior-auth denials (CO-197) begin in {_label(first_auth)} and shrink as providers adapt; "
                        "other denial reasons stay steady."),
        "speed_note": (f"A backlog in {_label(slow['month'])} left {late_share:.0%} of decisions past 30 days "
                       f"(about 1 claim in {round(1 / late_share)})."),
        "specialty_note": (f"{biggest['specialty']} is the largest share of allowed cost"
                           + (" and the most denied." if most_denied is biggest
                              else f"; {most_denied['specialty']} is the most denied.")),
    }


def build(db_path: Path, out: Path) -> Path:
    data = collect(db_path)
    text = narrative(data)
    html = TEMPLATE
    for key, value in text.items():
        html = html.replace(f"__{key.upper()}__", value)
    html = html.replace("__DATA__", json.dumps(data, separators=(",", ":"))) \
               .replace("__PLAN_COLORS__", json.dumps(PLAN_COLORS))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html)
    return out


TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Health Plan KPIs</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
<style>
:root { --ink:#0f172a; --muted:#475569; --dim:#94a3b8; --line:#e2e8f0; --bg:#f8fafc; --card:#fff;
        --accent:#1d4ed8; --warn:#b45309; --good:#0f766e; --bad:#b91c1c; }
* { box-sizing:border-box; min-width:0; }
body { margin:0; background:var(--bg); color:var(--ink); font:15px/1.55 Inter, system-ui, -apple-system, "Segoe UI", sans-serif; }
.wrap { max-width:1180px; margin:0 auto; padding:32px max(4vw,16px) 48px; }
header .eyebrow { color:var(--muted); font-size:13px; font-weight:500; }
h1 { font-size:clamp(24px,3.2vw,34px); line-height:1.15; margin:6px 0 8px; letter-spacing:-0.02em; text-wrap:balance; max-width:30ch; }
header p { color:var(--muted); margin:0; max-width:70ch; }
.tiles { display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); gap:12px; margin:24px 0; }
.tile { background:var(--card); border:1px solid var(--line); border-radius:12px; padding:16px 18px; }
.tile .label { color:var(--muted); font-size:13px; }
.tile .value { font-size:28px; font-weight:700; letter-spacing:-0.02em; margin:2px 0; font-variant-numeric:tabular-nums; }
.tile .delta { font-size:13px; color:var(--muted); font-variant-numeric:tabular-nums; }
.up-bad { color:var(--bad); } .down-good { color:var(--good); } .up-good { color:var(--good); } .down-bad { color:var(--bad); }
.grid { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:16px; }
.card { background:var(--card); border:1px solid var(--line); border-radius:12px; padding:18px 18px 12px; }
.card h2 { font-size:16px; margin:0 0 2px; letter-spacing:-0.01em; }
.card .note { color:var(--muted); font-size:13px; margin:0 0 10px; }
.chart { position:relative; height:280px; }
.wide { grid-column:1 / -1; }
table { width:100%; border-collapse:collapse; font-size:14px; font-variant-numeric:tabular-nums; }
th, td { padding:7px 6px; border-bottom:1px solid var(--line); text-align:right; }
th:first-child, td:first-child { text-align:left; }
th { color:var(--muted); font-weight:500; font-size:13px; }
.bar { display:inline-block; height:8px; background:var(--accent); border-radius:4px; vertical-align:middle; }
footer { color:var(--dim); font-size:13px; margin-top:28px; }
footer a { color:var(--muted); }
@media (max-width: 860px) { .tiles { grid-template-columns:repeat(2,minmax(0,1fr)); } .grid { grid-template-columns:minmax(0,1fr); } }
@media (max-width: 420px) { .tile .value { font-size:24px; } .chart { height:240px; } }
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div class="eyebrow">Health plan KPI dashboard · synthetic data · built with dbt + DuckDB</div>
    <h1>__TITLE__</h1>
    <p>__SUBTITLE__ Months shown grey are still receiving claims and will rise as late claims arrive.</p>
  </header>

  <section class="tiles" id="tiles"></section>

  <section class="grid">
    <div class="card wide">
      <h2>Allowed cost per member per month, by plan</h2>
      <p class="note">__PMPM_NOTE__</p>
      <div class="chart"><canvas id="pmpm"></canvas></div>
    </div>
    <div class="card">
      <h2>Denial rate by month decided</h2>
      <p class="note">__DENIAL_NOTE__</p>
      <div class="chart"><canvas id="denials"></canvas></div>
    </div>
    <div class="card">
      <h2>Adjudication speed</h2>
      <p class="note">__SPEED_NOTE__</p>
      <div class="chart"><canvas id="speed"></canvas></div>
    </div>
    <div class="card">
      <h2>Where the money goes (last 12 complete months)</h2>
      <p class="note">__SPECIALTY_NOTE__</p>
      <table id="specialty"></table>
    </div>
    <div class="card">
      <h2>Top denial reasons (last 12 months)</h2>
      <p class="note">CARC codes on denied claims.</p>
      <table id="reasons"></table>
    </div>
  </section>

  <footer>
    Source: <a href="https://github.com/ruchithareddyg27/payer-kpi-dashboard">github.com/ruchithareddyg27/payer-kpi-dashboard</a>.
    Every number comes from the dbt models in <code>models/kpi</code>. The data is synthetic, generated with known patterns.
  </footer>
</div>

<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.js"></script>
<script src="https://cdn.jsdelivr.net/npm/chartjs-plugin-annotation@3.0.1/dist/chartjs-plugin-annotation.min.js"></script>
<script>
{
const D = __DATA__;
const PLAN_COLORS = __PLAN_COLORS__;
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;","\"":"&quot;","'":"&#39;"}[c]));
const money = v => "$" + Math.round(v).toLocaleString("en-US");
const pct = (v, d = 1) => (v * 100).toFixed(d) + "%";
const label = iso => new Date(iso + "T00:00:00").toLocaleDateString("en-US", {month: "short", year: "2-digit"});

const complete = D.monthly.filter(m => m.is_complete);
const last = complete[complete.length - 1], prev = complete[complete.length - 2];
const yearAgo = complete.find(m => m.month === (+last.month.slice(0, 4) - 1) + last.month.slice(4));
const speedLast = D.turnaround.find(t => t.month === last.month) || D.turnaround[D.turnaround.length - 1];
const speedPrev = D.turnaround.find(t => t.month === prev.month);

function delta(cur, base, fmt, goodWhenDown) {
  if (base == null) return "";
  const diff = cur - base, cls = diff > 0 ? (goodWhenDown ? "up-bad" : "up-good") : (goodWhenDown ? "down-good" : "down-bad");
  return `<span class="${cls}">${diff >= 0 ? "▲" : "▼"} ${fmt(Math.abs(diff))}</span>`;
}
const tiles = [
  ["Allowed PMPM", money(last.allowed_pmpm), `${delta(last.allowed_pmpm, yearAgo?.allowed_pmpm, money, true)} vs ${yearAgo ? label(yearAgo.month) : "–"}`],
  ["Denial rate", pct(last.denial_rate), `${delta(last.denial_rate, prev.denial_rate, v => pct(v), true)} vs ${label(prev.month)}`],
  ["Claims per 1,000", Math.round(last.claims_per_1000).toLocaleString("en-US"), `${delta(last.claims_per_1000, yearAgo?.claims_per_1000, v => Math.round(v).toLocaleString("en-US"), true)} vs ${yearAgo ? label(yearAgo.month) : "–"}`],
  ["Decided within 30 days", pct(speedLast.within_30_days), `median ${speedLast.median_days} days · ${speedPrev ? delta(speedLast.within_30_days, speedPrev.within_30_days, v => pct(v), false) + " vs " + label(speedPrev.month) : ""}`],
];
document.getElementById("tiles").innerHTML = tiles.map(([l, v, d]) =>
  `<div class="tile"><div class="label">${esc(l)} · ${esc(label(last.month))}</div><div class="value">${v}</div><div class="delta">${d}</div></div>`).join("");

Chart.defaults.font.family = "Inter, system-ui, sans-serif";
Chart.defaults.color = "#475569";
Chart.defaults.plugins.legend.labels.boxWidth = 12;
const months = [...new Set(D.by_plan.map(r => r.month))];
const incompleteFrom = D.monthly.findIndex(m => !m.is_complete);

new Chart(document.getElementById("pmpm"), {
  type: "line",
  data: { labels: months.map(label), datasets: Object.keys(PLAN_COLORS).map(plan => ({
    label: plan, borderColor: PLAN_COLORS[plan], backgroundColor: PLAN_COLORS[plan], borderWidth: 2, pointRadius: 0, tension: 0.25,
    data: months.map(m => D.by_plan.find(r => r.month === m && r.plan_code === plan)?.allowed_pmpm ?? null),
    segment: { borderDash: ctx => ctx.p1DataIndex >= incompleteFrom && incompleteFrom >= 0 ? [4, 4] : undefined,
               borderColor: ctx => ctx.p1DataIndex >= incompleteFrom && incompleteFrom >= 0 ? "#cbd5e1" : undefined } })) },
  options: { maintainAspectRatio: false, interaction: { mode: "index", intersect: false },
    scales: { y: { ticks: { callback: v => "$" + v } }, x: { grid: { display: false } } },
    plugins: { tooltip: { callbacks: { label: c => `${c.dataset.label}: ${money(c.parsed.y)}` } } } }
});

const dMonths = D.denials.filter(r => r.month <= last.month);
const ruleIdx = dMonths.findIndex(r => r.month === "2026-03-01");
new Chart(document.getElementById("denials"), {
  type: "bar",
  data: { labels: dMonths.map(r => label(r.month)), datasets: [
    { label: "Prior auth (CO-197)", data: dMonths.map(r => (r.prior_auth || 0) / r.adjudicated * 100), backgroundColor: "#b45309", stack: "d" },
    { label: "Other reasons", data: dMonths.map(r => (r.other_denials || 0) / r.adjudicated * 100), backgroundColor: "#94a3b8", stack: "d" } ] },
  options: { maintainAspectRatio: false,
    scales: { x: { stacked: true, grid: { display: false } }, y: { stacked: true, ticks: { callback: v => v + "%" } } },
    plugins: { tooltip: { callbacks: { label: c => `${c.dataset.label}: ${c.parsed.y.toFixed(1)}%` } },
      annotation: ruleIdx < 0 ? {} : { annotations: { rule: { type: "line", xMin: ruleIdx - 0.5, xMax: ruleIdx - 0.5,
        borderColor: "#0f172a", borderWidth: 1, borderDash: [3, 3],
        label: { display: true, content: "Prior-auth rule", position: "start", backgroundColor: "#0f172a", font: { size: 11 } } } } } } }
});

const tMonths = D.turnaround.filter(r => r.month <= last.month);
new Chart(document.getElementById("speed"), {
  data: { labels: tMonths.map(r => label(r.month)), datasets: [
    { type: "line", label: "Within 30 days", data: tMonths.map(r => r.within_30_days * 100), borderColor: "#0f766e", backgroundColor: "#0f766e", pointRadius: 0, borderWidth: 2, yAxisID: "y" },
    { type: "bar", label: "Median days", data: tMonths.map(r => r.median_days), backgroundColor: "#cbd5e1", yAxisID: "y1" } ] },
  options: { maintainAspectRatio: false,
    scales: { x: { grid: { display: false } }, y: { min: 70, max: 100, ticks: { callback: v => v + "%" } },
              y1: { position: "right", grid: { display: false }, ticks: { callback: v => v + "d" } } } }
});

const maxShare = Math.max(...D.specialty.map(s => s.share_of_allowed));
document.getElementById("specialty").innerHTML = `<thead><tr><th>Specialty</th><th>Share of allowed</th><th>Allowed</th><th>Denial rate</th></tr></thead><tbody>` +
  D.specialty.map(s => `<tr><td>${esc(s.specialty)}</td><td><span class="bar" style="width:${(s.share_of_allowed / maxShare * 70).toFixed(0)}px"></span> ${pct(s.share_of_allowed, 0)}</td><td>${money(s.allowed)}</td><td>${pct(s.denial_rate)}</td></tr>`).join("") + "</tbody>";

const totalDen = D.reasons.reduce((a, r) => a + r.claims, 0);
document.getElementById("reasons").innerHTML = `<thead><tr><th>Code</th><th>Reason</th><th>Claims</th><th>Share</th></tr></thead><tbody>` +
  D.reasons.map(r => `<tr><td>${esc(r.code)}</td><td style="text-align:left">${esc(r.reason)}</td><td>${r.claims.toLocaleString("en-US")}</td><td>${pct(r.claims / totalDen, 0)}</td></tr>`).join("") + "</tbody>";
}
</script>
</body>
</html>
"""
