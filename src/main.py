"""HTTP-приложение с ограничением нагрузки и трассировкой."""

import logging
import os
from functools import lru_cache
from threading import Lock
from time import perf_counter
from typing import Literal

import httpx
import torch
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import ConsoleSpanExporter, SimpleSpanProcessor
from pydantic import BaseModel, ConfigDict

from .domain import Forecast, Horizon, Series, Source, Symbol, forecast
from .quotes import ROOT, Provider, load

LOG = logging.getLogger("uvicorn.error")
LOCK = Lock()
torch.set_num_threads(1)


class Request(BaseModel):
    """Параметры прогноза."""

    model_config = ConfigDict(extra="forbid")
    symbol: Symbol
    horizon: Horizon = 30
    source: Source = "snapshot"


@lru_cache(maxsize=12)
def compute(symbol: Symbol, source: Source, history: Series) -> Forecast:
    """Сохранить результат на 90 сессий до изменения входного ряда."""
    return forecast(symbol, source, history, 90)


def create_app(provider: Provider = load, *, export: bool = False) -> FastAPI:
    """Собрать приложение с подменяемым источником и экспортом спанов."""
    api = FastAPI(title="Stocker · Прогноз котировок", version="1.0.0", redoc_url=None)
    traces = TracerProvider()
    if export:
        traces.add_span_processor(SimpleSpanProcessor(ConsoleSpanExporter()))
    FastAPIInstrumentor.instrument_app(api, tracer_provider=traces)
    tracer = traces.get_tracer(__name__)
    api.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")

    @api.get("/", include_in_schema=False)
    def home() -> FileResponse:
        """Открыть панель прогноза."""
        return FileResponse(ROOT / "static" / "index.html")

    @api.get("/health")
    def health() -> dict[str, Literal["ok"]]:
        """Проверить работоспособность без обращения к сети."""
        return {"status": "ok"}

    @api.post(
        "/api/forecast",
        responses={
            422: {"description": "Ошибка входных данных"},
            502: {"description": "Ошибка источника"},
            503: {"description": "Расчёт недоступен"},
        },
    )
    def predict(query: Request) -> Forecast:
        """Получить историю, однодневную проверку и рекурсивный прогноз."""
        started = perf_counter()
        try:
            with tracer.start_as_current_span("quotes.load"):
                data = provider(query.symbol, query.source)
            with tracer.start_as_current_span("stocker.forecast") as span:
                span.set_attribute("ticker", query.symbol.value)
                span.set_attribute("horizon", query.horizon)
                if not LOCK.acquire(timeout=15):  # pylint: disable=consider-using-with
                    raise HTTPException(503, "Модель занята. Повторите запрос позже.")
                try:
                    result = compute(query.symbol, query.source, data)
                finally:
                    LOCK.release()
        except (
            ValueError,
            TypeError,
            KeyError,
            IndexError,
            OSError,
            httpx.HTTPError,
        ) as exc:
            LOG.warning("Ошибка котировок %s: %s", query.symbol, type(exc).__name__)
            raise HTTPException(
                502, "Котировки недоступны или повреждены. Проверьте источник."
            ) from exc
        except (ArithmeticError, RuntimeError) as exc:
            LOG.exception("Ошибка модели %s", query.symbol)
            raise HTTPException(503, "Не удалось построить прогноз") from exc
        LOG.info(
            "ticker=%s source=%s horizon=%d seconds=%.3f",
            query.symbol,
            query.source,
            query.horizon,
            perf_counter() - started,
        )
        return result.model_copy(update={"future": result.future[: query.horizon]})

    return api


app = create_app(export=os.getenv("TRACE_CONSOLE") == "1")
