"""Opt-in OTLP streaming timings. Never attach text, identifiers, exception details or audio."""
import logging
import os
from contextlib import contextmanager, suppress
from contextvars import ContextVar
from functools import lru_cache

_active = ContextVar("turn_timings", default=None)


@lru_cache(maxsize=1)
def _tracer():
    if os.getenv("HAANJI_TRACING") != "1":
        return None
    try:
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor

        endpoint = os.environ["OTEL_EXPORTER_OTLP_TRACES_ENDPOINT"].strip()
        if not endpoint:
            raise ValueError
        exporter = OTLPSpanExporter(endpoint=endpoint)
        provider = TracerProvider(resource=Resource({"service.name": "haanji"}))
        provider.add_span_processor(BatchSpanProcessor(exporter))
        return provider.get_tracer("haanji.streaming")
    except Exception:
        logging.getLogger(__name__).warning("Tracing unavailable. Check the tracing extra and OTLP configuration.")
        return None


def record_ms(stage: str, ms: float) -> None:
    metrics = _active.get()
    if metrics is not None and stage in ("llm", "tts") and type(ms) in (float, int):
        key = f"haanji.{stage}_ms"
        metrics[key] += ms


@contextmanager
def turn(stt_tail_ms: float | None):
    tracer = _tracer()
    if tracer is None:
        yield
        return
    metrics = {"haanji.llm_ms": 0.0, "haanji.tts_ms": 0.0, "haanji.completed": False}
    if stt_tail_ms is not None:
        metrics["haanji.stt_last_partial_to_final_ms"] = stt_tail_ms
    token = _active.set(metrics)
    span = None
    with suppress(Exception):
        span = tracer.start_span("haanji.stream.turn")
    try:
        yield
        metrics["haanji.completed"] = True
    finally:
        _active.reset(token)
        if span is not None:
            with suppress(Exception):
                span.set_attributes(metrics)
                span.end()
