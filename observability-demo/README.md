# Observability demo

A small, interview-ready observability demo built on the lab's real
stack: **Prometheus v3.16.0** (in-cluster, namespace `monitoring`),
**Grafana 13.3.0** (kubebase host), **Loki 3.7.9** (kubebase host),
**Alloy 1.21.3**, and an **OpenTelemetry Collector** (new here — the
lab had traces nowhere until this demo). A tiny Python service emits
traces, metrics, and logs; Prometheus scrapes it; Grafana shows it;
burn-rate alerts watch its SLOs.

## Layout

| Path | What it is |
|---|---|
| `app/app.py` | The demo service (stdlib HTTP, ~150 lines) |
| `app/requirements.txt` | `prometheus_client` + OTel SDK, pinned |
| `app/Dockerfile` | `python:3.13-alpine`, `IfNotPresent` (air gap) |
| `app/loadgen.sh` | Local load generator |
| `collector/otel-collector-config.yaml` | Collector ConfigMap — OTLP in, Loki + Prometheus out |
| `collector/otel-collector-deploy.yaml` | Collector Deployment + Service (`monitoring`) |
| `k8s/app-deploy.yaml` | App Deployment (2 replicas) + Service |
| `k8s/loadgen-job.yaml` | 10-minute in-cluster traffic Job |
| `prometheus/scrape-snippet.yaml` | Two scrape jobs + `rule_files` to merge into `kueue/prometheus-config.yaml` |
| `prometheus/alert-rules.yaml` | Recording rules + up/error/latency/burn-rate alerts |
| `prometheus/slos.yaml` | SLO definitions (99.9% availability, 99% < 500ms, 30d) |
| `grafana/observability-demo-dashboard.json` | Grafana dashboard (datasource uid `prometheus`) |
| `interview-walkthrough.md` | Talking points for walking an interviewer through it |

## Run it locally (no cluster needed)

```bash
cd app
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python app.py                 # listens on :8080, traces no-op without a Collector
./loadgen.sh http://localhost:8080 60
curl localhost:8080/metrics  # Prometheus exposition format
```

Without the OTel SDK installed the app still runs — tracing degrades
to a no-op and it prints `otel=off`. With the SDK but no Collector,
spans are exported and dropped (harmless for a local run).

## Deploy it in the lab

The lab is air-gapped, so build the image on a machine with internet
first and pre-pull it (and `otel/opentelemetry-collector-contrib:0.122.0`)
onto a node, as the kueue README describes for its images.

```bash
# 1. Collector (namespace monitoring)
kubectl apply -f collector/otel-collector-config.yaml
kubectl apply -f collector/otel-collector-deploy.yaml

# 2. App (namespace observability-demo)
kubectl apply -f k8s/app-deploy.yaml

# 3. Prometheus: merge the two jobs from prometheus/scrape-snippet.yaml
#    into kueue/prometheus-config.yaml, add rule_files, and mount
#    alert-rules.yaml into the Prometheus Deployment at
#    /etc/prometheus/rules/ (add a ConfigMap volume + volumeMount to
#    kueue/prometheus-deploy.yaml). Then reload:
kubectl -n monitoring rollout restart deploy/prometheus
#    or: curl -X POST http://<prometheus>:9090/-/reload

# 4. Grafana dashboard: copy grafana/observability-demo-dashboard.json
#    into monitoring/grafana/provisioning/dashboards/ on kubebase
#    (folder "Homelab" picks it up within 30s), or import it in the UI.

# 5. Traffic so the panels have data:
kubectl apply -f k8s/loadgen-job.yaml
```

## Verify

```bash
kubectl -n observability-demo get pods                    # app 2/2 Running
kubectl -n monitoring get pods -l app=otel-collector      # collector 1/1
curl -s http://<any-worker>:30090/api/v1/targets | grep observability-demo
# Prometheus UI: Targets shows observability-demo + otel-collector UP
# Grafana: "Observability demo" dashboard, request-rate panel moving
# Loki/Explore: {service_name="observability-demo"} shows trace spans
```

## Known limits (be honest about these in an interview)

- **Traces via Loki is unverified in this lab.** Loki 3.7.x accepts
  OTLP traces, but nobody has pushed a span into this Loki yet. If
  `/otlp/v1/traces` rejects spans, the Collector's `logging` exporter
  still shows them, and the metrics/SLO half of the demo is unaffected.
  A Loki Service in `monitoring` may also need creating — Loki
  currently runs as a host service on kubebase, not in-cluster.
- **30d SLOs, 15d retention.** Prometheus keeps 15 days, so the
  burn-rate alerts watch 7d windows (see `prometheus/slos.yaml`).
- **Synthetic 2% failure rate.** `/checkout` fails ~2% of the time by
  design, so the raw error rate sits above the 0.1% budget at low
  traffic. The burn alerts are tuned to fire on *changes* (14.4x/6x
  budget), not on the baseline — say so out loud in the walkthrough.
- **No alert routing yet.** Alerts fire in Prometheus; nothing pages
  anybody (no Alertmanager in the lab). The demo proves detection,
  not notification.
