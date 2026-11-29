# Interview walkthrough — observability demo

Short talking points for walking an interviewer through this demo.
Total: about 10 minutes if they let you run it live, 5 minutes as a
narrated tour. Start the load generator *before* the call so the
panels have data.

## 1. The one-line pitch (30 seconds)

> "A tiny shop service, fully instrumented with OpenTelemetry, running
> on my 7-node K3s homelab. Traces go through an OTel Collector into
> Loki, metrics into Prometheus, and the whole thing is watched by
> SLO burn-rate alerts on a Grafana dashboard. I can show you a
> failure happening and the alert firing."

## 2. What the demo proves (the claims, in order)

1. **Instrumentation is real, not screenshots.** `app/app.py` emits
   OTel traces (one span per request, a child span for the simulated
   inventory lookup) and Prometheus metrics from the same code path.
   No sidecar magic — the service owns its telemetry.
2. **The pipeline is boring on purpose.** OTLP → Collector → Loki
   (traces) + Prometheus (metrics). One Collector, two exporters; the
   Collector's own metrics are scraped too, so a dead Collector is
   itself an alert (`OtelCollectorDown`).
3. **SLOs drive the alerts, not thresholds.** Availability 99.9% and
   99% of requests under 500ms, both 30-day objectives, enforced by
   multi-window burn-rate alerts (page at 14.4x budget over 1h, ticket
   at 6x over 6h) — the SRE Workbook method, not "error rate > 5%".
4. **I know where the demo cheats.** Say these out loud; interviewers
   notice honesty more than polish (see "Honest limits" below).

## 3. Live run order (if you have a screen to share)

1. `kubectl get pods -n observability-demo` — 2 replicas up.
2. Grafana → "Observability demo" dashboard: request rate moving,
   p95 latency, 7d availability gauge, burn-rate panel.
3. Kill a pod (`kubectl delete pod …`) — watch the "Service up" stat
   dip and recover; the availability gauge barely moves (2 replicas).
   Point: the SLO absorbs a single pod loss; that's the point of an
   SLO.
4. Grafana Explore → Loki `{service_name="observability-demo"}` —
   show a trace: `GET /checkout` → `inventory.lookup` child span with
   its own timing. If traces aren't in Loki yet, say so and show the
   Collector's `logging` exporter output instead.
5. Prometheus → Alerts: show `ObservabilityDemoAvailabilityBurnFast`
   as inactive, and explain what would trip it: "error ratio above
   14.4% for an hour *and* five minutes — at this rate the 30-day
   budget is gone in about two days."

## 4. What each alert / SLO shows

| Alert | What it proves you understand |
|---|---|
| `ObservabilityDemoDown` | Scraping as a health signal; `up == 0` is the cheapest alert there is |
| `ObservabilityDemoAvailabilityBurnFast` (page) | Multi-window burn rate; the 5m confirmation window is what stops paging on noise at low traffic |
| `ObservabilityDemoAvailabilityBurnSlow` (ticket) | Slow burn = budget exhaustion in days, not minutes — different urgency, different channel |
| `ObservabilityDemoLatencyBurnFast` | Latency as an SLO, from histogram buckets, not averages |
| `OtelCollectorDown` | Observing the observer — telemetry pipeline failure is itself an incident |

## 5. Honest limits (say these before they ask)

- **Traces into Loki are unverified** — Loki 3.7 accepts OTLP, but no
  span has been pushed into this lab's Loki yet. Metrics and SLOs are
  verified paths; traces are the newest piece.
- **30-day SLO, 15-day retention** — Prometheus keeps 15 days, so the
  alerts watch 7-day windows. The objective is still 30 days; the
  windows widen when retention does.
- **The 2% synthetic failure rate** means the raw error rate sits
  above the 0.1% budget at low traffic. The burn alerts fire on
  *changes* above baseline, and that tension is deliberate — it
  shows you know a synthetic error rate and a 99.9% SLO don't mix
  at low volume.
- **No Alertmanager** — alerts fire in Prometheus, nothing pages
  anyone yet. Detection is proven; notification is the next step.

## 6. Likely follow-up questions (and short answers)

- *"Why Loki for traces instead of Tempo?"* — "The lab already runs
  Loki for logs and has no Tempo. Loki 3.x ingests OTLP traces, so
  traces reuse the existing backend. If trace volume grew, Tempo is
  the obvious next step — same OTLP, different exporter."
- *"Why not the OTel Operator / Prometheus Operator?"* — "Air-gapped
  lab, plain manifests, and I wanted the scrape config visible in
  git. Operators hide the config I want to be able to explain."
- *"What would you do next?"* — "Alertmanager with a real route,
  exemplars linking metrics to traces, and retention past 30 days so
  the SLO windows match the objectives."
