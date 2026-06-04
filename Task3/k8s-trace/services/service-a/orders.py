"""service-a: Order Service.

Принимает HTTP-запрос, вызывает service-b (Pricing Service) для расчёта
стоимости и возвращает результат. Благодаря OpenTelemetry оба вызова
(service-a -> service-b) попадают в один распределённый трейс: контекст
трассировки автоматически прокидывается в заголовках исходящего HTTP-запроса
через RequestsInstrumentor, а на стороне service-b извлекается через
FastAPIInstrumentor.
"""
import os

import requests
from fastapi import FastAPI
from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.requests import RequestsInstrumentor


def setup_tracing(service_name: str) -> None:
    """Настраивает экспорт трейсов в OTel-коллектор Jaeger по OTLP/gRPC."""
    endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://simplest-collector:4317")
    provider = TracerProvider(resource=Resource.create({"service.name": service_name}))
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint, insecure=True)))
    trace.set_tracer_provider(provider)


app = FastAPI(title="Order Service")

setup_tracing("order-service")
FastAPIInstrumentor.instrument_app(app)   # входящие запросы -> создаёт серверный спан
RequestsInstrumentor().instrument()       # исходящие запросы -> прокидывает trace-контекст

PRICING_SERVICE_URL = os.getenv("PRICING_SERVICE_URL", "http://service-b:8080")


def _fetch_price(order_id: str, model_complexity: int) -> dict:
    """Вызывает service-b внутри отдельного спана с бизнес-атрибутами заказа."""
    tracer = trace.get_tracer(__name__)
    with tracer.start_as_current_span("get_order_price") as span:
        span.set_attribute("order.id", order_id)
        span.set_attribute("model.complexity", model_complexity)

        response = requests.get(
            f"{PRICING_SERVICE_URL}/calculate",
            params={"order_id": order_id, "complexity": model_complexity},
            timeout=5,
        )
        return response.json()


@app.get("/")
def root():
    """Корневой эндпоинт для простой проверки (wget -qO- http://service-a:8080).

    Делает демо-заказ и обращается к service-b, чтобы вызов целиком попал в трейс.
    """
    demo_order_id = "demo-1"
    price = _fetch_price(demo_order_id, model_complexity=3)
    return {"service": "order-service", "order_id": demo_order_id, "pricing": price}


@app.get("/orders/{order_id}/price")
def get_order_price(order_id: str):
    """Возвращает стоимость конкретного заказа, рассчитанную в service-b."""
    # допустим, сложность модели (число полигонов) мы получили из БД
    model_complexity = 3
    price = _fetch_price(order_id, model_complexity)
    return {"order_id": order_id, "pricing": price}
