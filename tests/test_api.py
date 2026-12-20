from unittest.mock import Mock

import httpx
import pytest
from fastapi.testclient import TestClient

from src.main import app, compute, create_app
from src.quotes import Symbol, load


def test_application():
    with TestClient(app) as client:
        assert client.get("/health").json() == {"status": "ok"}
        assert "Stocker" in client.get("/").text
        assert client.get("/static/app.js").status_code == 200
        assert "/api/forecast" in client.get("/openapi.json").json()["paths"]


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
def test_invalid(payload):
    with TestClient(app) as client:
        assert client.post("/api/forecast", json=payload).status_code == 422


def test_real_model_and_cache():
    compute.cache_clear()
    with TestClient(app) as client:
        responses = [
            client.post("/api/forecast", json={"symbol": "AAPL", "horizon": n}).json()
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
def test_errors(exc, status):
    with TestClient(create_app(Mock(side_effect=exc))) as client:
        assert (
            client.post("/api/forecast", json={"symbol": "AAPL"}).status_code == status
        )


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
