#!/usr/bin/env python3
"""Observability demo service — a tiny instrumented HTTP shop.

Endpoints:
  GET /           — hello, fast
  GET /checkout   — simulated checkout: does an "inventory lookup" child
                    span, sleeps 50-250 ms, fails ~2% of the time
  GET /healthz    — liveness probe (always 200, uninstrumented)
  GET /metrics    — Prometheus scrape endpoint

Instrumentation:
  * Traces: OpenTelemetry SDK, OTLP/HTTP to the Collector
    (OTEL_EXPORTER_OTLP_ENDPOINT, default http://localhost:4318).
    If the OTel packages are not installed the service still runs —
    tracing degrades to a no-op so the demo works on a bare laptop.
  * Metrics: prometheus_client, same counter/histogram shape the
    alert rules in ../prometheus/ expect:
      http_requests_total{method,route,status}
      http_request_duration_seconds{method,route} (histogram)

Stdlib-only HTTP server (no Flask) so the image stays small and the
code stays readable in an interview. Python 3.12+.
"""

import json
import os
import random
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

# --- Metrics (prometheus_client is the only hard dependency) -----------
try:
    from prometheus_client import (
        CONTENT_TYPE_LATEST,
        REGISTRY,
        Counter,
        Histogram,
        generate_latest,
    )
except ImportError:  # pragma: no cover - exercised only without the dep
    raise SystemExit(
        "prometheus_client is required: pip install -r requirements.txt"
    )

REQUESTS = Counter(
    "http_requests_total",
    "Total HTTP requests.",
    ["method", "route", "status"],
)
LATENCY = Histogram(
    "http_request_duration_seconds",
    "HTTP request latency in seconds.",
    ["method", "route"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0),
)

# --- Tracing (optional: no-op when the OTel SDK is absent) -------------
try:
    from opentelemetry import trace
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import (
        OTLPSpanExporter,
    )
    from opentelemetry.sdk.resources import SERVICE_NAME, Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    trace.set_tracer_provider(
        TracerProvider(
            resource=Resource.create(
                {SERVICE_NAME: os.environ.get("OTEL_SERVICE_NAME", "observability-demo")}
            )
        )
    )
    trace.get_tracer_provider().add_span_processor(
        BatchSpanProcessor(
            OTLPSpanExporter(
                endpoint=os.environ.get(
                    "OTEL_EXPORTER_OTLP_ENDPOINT", "http://localhost:4318"
                )
                + "/v1/traces"
            )
        )
    )
    TRACER = trace.get_tracer("observability-demo")
    _OTEL = True
except ImportError:  # pragma: no cover
    import contextlib

    TRACER = None
    _OTEL = False

    @contextlib.contextmanager
    def _noop_span(*_args, **_kwargs):
        yield None


def _span(name):
    """Return a span context manager, real or no-op."""
    if _OTEL:
        return TRACER.start_as_current_span(name)
    return _noop_span()


def _inventory_lookup():
    """Simulated downstream call — its own child span, 20-120 ms."""
    with _span("inventory.lookup"):
        time.sleep(random.uniform(0.02, 0.12))
        return {"sku": "demo-widget", "stock": random.randint(0, 50)}


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *_args):  # keep stdout clean; logs go to Loki via Alloy
        pass

    def _send(self, status, body, content_type="application/json"):
        payload = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        route = urlparse(self.path).path
        start = time.monotonic()
        status = 200
        try:
            with _span(f"GET {route}"):
                if route == "/":
                    body = {"service": "observability-demo", "ok": True}
                elif route == "/healthz":
                    body = {"status": "ok"}
                elif route == "/checkout":
                    item = _inventory_lookup()
                    time.sleep(random.uniform(0.05, 0.25))
                    if random.random() < 0.02:  # ~2% synthetic failures
                        status = 500
                        body = {"error": "payment gateway timeout (simulated)"}
                    else:
                        body = {"order": "placed", "item": item}
                elif route == "/metrics":
                    self._send(200, generate_latest(REGISTRY), CONTENT_TYPE_LATEST)
                    return
                else:
                    status = 404
                    body = {"error": "not found"}
        except BrokenPipeError:
            return
        finally:
            LATENCY.labels(self.command, route).observe(time.monotonic() - start)
        REQUESTS.labels(self.command, route, str(status)).inc()
        self._send(status, body)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8080"))
    print(
        f"observability-demo listening on :{port} "
        f"(otel={'on' if _OTEL else 'off — SDK not installed'})",
        flush=True,
    )
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()
