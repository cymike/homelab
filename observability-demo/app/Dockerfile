# observability-demo — tiny instrumented Python service.
# Matches the repo's air-gap habit: IfNotPresent, pinned base image.
FROM python:3.13-alpine
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app.py .
ENV PORT=8080
ENV OTEL_SERVICE_NAME=observability-demo
# In-cluster the Collector lives at otel-collector.monitoring.svc.cluster.local:4318
ENV OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector.monitoring.svc.cluster.local:4318
EXPOSE 8080
USER 1000
CMD ["python", "app.py"]
