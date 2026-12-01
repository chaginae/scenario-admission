from __future__ import annotations

import json
import logging
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse, Response
from prometheus_client import CONTENT_TYPE_LATEST, CollectorRegistry, Counter, Gauge, generate_latest

from scenario_admission.config import Settings, load_settings
from scenario_admission.evaluate import evaluate
from scenario_admission.stats import RequestStats
from scenario_admission.store import ReportStore

logger = logging.getLogger("scenario_admission")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or load_settings()
    logging.getLogger("scenario_admission").setLevel(settings.log_level.upper())

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        yield
        app.state.store.close()

    app = FastAPI(
        title="Сервис допуска сценария",
        version=settings.version,
        summary="Проверка сценария эксперимента до запуска",
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.stats = RequestStats()
    app.state.store = ReportStore(settings.sqlite_path)

    registry = CollectorRegistry()
    requests_total = Counter(
        "admission_requests_total",
        "Число обработанных HTTP-запросов",
        ["status"],
        registry=registry,
    )
    violations_total = Counter(
        "admission_violations_total",
        "Нарушения, найденные методом",
        ["class_id"],
        registry=registry,
    )
    Gauge("admission_up", "Процесс сервиса запущен", registry=registry).set(1)
    app.state.registry = registry
    app.state.requests_total = requests_total
    app.state.violations_total = violations_total
    _setup_tracing(app, settings)

    @app.middleware("http")
    async def count_requests(request: Request, call_next):
        try:
            response = await call_next(request)
        except Exception:
            app.state.stats.record(500)
            app.state.requests_total.labels(status="500").inc()
            raise
        app.state.stats.record(response.status_code)
        app.state.requests_total.labels(status=str(response.status_code)).inc()
        return response

    @app.get("/")
    def root() -> dict:
        return {
            "service": settings.service_name,
            "version": settings.version,
            "stats": "/stats",
            "validate": "/v1/scenarios/validate",
            "docs": "/docs",
        }

    @app.get("/stats")
    def stats() -> dict:
        snapshot = app.state.stats.snapshot()
        return {
            "service": settings.service_name,
            "version": settings.version,
            "started_at": snapshot["started_at"],
            "requests": snapshot["requests"],
        }

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok"}

    @app.get("/metrics")
    def metrics() -> Response:
        return Response(content=generate_latest(app.state.registry), media_type=CONTENT_TYPE_LATEST)

    @app.post("/v1/scenarios/validate")
    async def validate(request: Request, mode: str = Query(default="method")) -> JSONResponse:
        if mode not in {"method", "baseline", "both"}:
            raise HTTPException(status_code=400, detail="mode должен быть method, baseline или both")
        try:
            document = await request.json()
        except json.JSONDecodeError as exc:
            raise HTTPException(status_code=400, detail="тело не является JSON") from exc
        try:
            report = evaluate(document, mode=mode, marking_limit=settings.marking_limit)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        counted = report["reports"].get("method") or report["reports"].get("baseline") or {"violations": []}
        for item in counted["violations"]:
            app.state.violations_total.labels(class_id=str(item["class_id"])).inc()

        report_id = app.state.store.save(
            created_at=datetime.now(timezone.utc).isoformat(),
            scenario_name=report["scenario"] or "",
            mode=mode,
            body=json.dumps(report, ensure_ascii=False),
        )
        report["report_id"] = report_id
        logger.info(
            "проверка %s mode=%s нарушений=%s",
            report["scenario"],
            mode,
            len(counted["violations"]),
        )
        return JSONResponse(report)

    @app.get("/v1/reports/{report_id}")
    def read_report(report_id: str) -> JSONResponse:
        body = app.state.store.get(report_id)
        if body is None:
            raise HTTPException(status_code=404, detail="отчёт не найден")
        report = json.loads(body)
        report["report_id"] = report_id
        return JSONResponse(report)

    return app


def _setup_tracing(app: FastAPI, settings: Settings) -> None:
    if not settings.otel_endpoint:
        return
    from opentelemetry import trace
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    endpoint = settings.otel_endpoint.rstrip("/")
    if not endpoint.endswith("/v1/traces"):
        endpoint += "/v1/traces"
    provider = TracerProvider(
        resource=Resource.create(
            {"service.name": settings.service_name, "service.version": settings.version}
        )
    )
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint)))
    trace.set_tracer_provider(provider)
    FastAPIInstrumentor.instrument_app(app)
