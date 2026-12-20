from unittest.mock import Mock

import httpx
import pytest
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from src.main import app, compute, create_app
from src.quotes import Symbol, load


@pytest.fixture
def anyio_backend():
    return "asyncio"


def client_for(application):
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=application), base_url="http://test"
    )


@pytest.mark.anyio
async def test_application():
    async with client_for(app) as client:
        assert (await client.get("/health")).json() == {"status": "ok"}
        assert "Stocker" in (await client.get("/")).text
        assert (await client.get("/static/app.js")).status_code == 200
        assert "/api/forecast" in (await client.get("/openapi.json")).json()["paths"]


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"symbol": "../x"},
        {"symbol": "AAPL", "horizon": 8},
        {"symbol": "MSFT", "source": "bad"},
        {"symbol": "MSFT", "token": "x"},
    ],
)
@pytest.mark.anyio
async def test_invalid(payload):
    async with client_for(app) as client:
        assert (await client.post("/api/forecast", json=payload)).status_code == 422


@pytest.mark.anyio
async def test_real_model_and_cache():
    compute.cache_clear()
    async with client_for(app) as client:
        responses = [
            (
                await client.post(
                    "/api/forecast", json={"symbol": "AAPL", "horizon": n}
                )
            ).json()
            for n in (7, 30, 90)
        ]
    assert compute.cache_info().hits == 2
    assert [len(r["future"]) for r in responses] == [7, 30, 90]
    assert responses[0]["future"] == responses[2]["future"][:7]
    assert len(responses[0]["validation"]) == 30
    assert responses[0]["future"][0][0] == "2026-12-21"
    assert responses[0]["baseline"]["mae"] == 3.728
    assert all(price > 0 for _, price in responses[2]["future"])


@pytest.mark.parametrize(
    ("exc", "status"),
    [(httpx.ReadTimeout("timeout"), 502), (KeyError(), 502), (ArithmeticError(), 503)],
)
@pytest.mark.anyio
async def test_errors(exc, status):
    async with client_for(create_app(Mock(side_effect=exc))) as client:
        assert (
            await client.post("/api/forecast", json={"symbol": "AAPL"})
        ).status_code == status


def test_live(monkeypatch):
    result = {
        "timestamp": [1609459200, 1609545600, 4102444800],
        "indicators": {"quote": [{"close": [34.567, None, 50]}]},
        "meta": {"symbol": "AAPL", "currency": "USD"},
    }
    response = httpx.Response(
        200,
        request=httpx.Request("GET", "https://example.org"),
        json={"chart": {"result": [result]}},
    )
    monkeypatch.setattr(httpx, "get", Mock(return_value=response))
    rows = load(Symbol.AAPL, "live")
    assert len(rows) == 1 and rows[0].close == 34.57
    with pytest.raises(ValueError):
        load(Symbol.TSLA, "live")


@pytest.mark.anyio
async def test_busy_and_trace(monkeypatch):
    exporter = InMemorySpanExporter()
    monkeypatch.setattr("src.main.ConsoleSpanExporter", lambda: exporter)
    lock = Mock()
    lock.acquire.return_value = False
    monkeypatch.setattr("src.main.LOCK", lock)
    async with client_for(create_app(export=True)) as client:
        response = await client.post("/api/forecast", json={"symbol": "MSFT"})
    assert response.status_code == 503
    assert "stocker.forecast" in {s.name for s in exporter.get_finished_spans()}
    lock.release.assert_not_called()
