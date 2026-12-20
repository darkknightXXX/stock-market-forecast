from datetime import date, timedelta

import pytest
import torch

from src.domain import Point, Symbol, forecast, score, sessions, validate
from src.quotes import snapshot
from src.stocker.lstm import get_lstm_input, run


@pytest.fixture
def series_factory():
    def make(n=150):
        return tuple(
            Point(date(2024, 1, 1) + timedelta(days=i), 100 + i) for i in range(n)
        )

    return make


@pytest.mark.parametrize("ticker", list(Symbol))
def test_snapshots(ticker):
    rows = snapshot(ticker)
    validate(rows)
    assert len(rows) == 501
    assert rows[-1].day == date(2026, 12, 18)


@pytest.mark.parametrize("bad", [0, -1, float("nan"), float("inf")])
def test_bad_value(series_factory, bad):
    rows = series_factory()
    with pytest.raises(ValueError):
        validate((*rows[:-1], Point(rows[-1].day, bad)))


def test_order_and_size(series_factory):
    rows = series_factory()
    for data in (rows[:99], rows[::-1], (*rows, rows[-1]), series_factory(601)):
        with pytest.raises(ValueError):
            validate(data)


def test_windows():
    windows = get_lstm_input(torch.arange(5), 2)
    assert windows.squeeze(-1).tolist() == [[0, 1, 2], [1, 2, 3], [2, 3, 4]]


@pytest.mark.parametrize("values", [[1.0] * 25, [1.0] * 150, [float("nan")] * 150])
def test_bad_train(values):
    with pytest.raises(ValueError):
        run(values, 30, 7)


def test_accuracy():
    result = score([100, 200], [90, 230])
    assert (result.mae, result.mape) == (20, 12.5)
    with pytest.raises(ValueError):
        score([10, 20], [10])


def test_trading_calendar():
    assert sessions(date(2024, 7, 3), 2) == [date(2024, 7, 5), date(2024, 7, 8)]


@pytest.mark.parametrize("horizon", [7, 30, 90])
def test_alignment(series_factory, horizon):
    def model(prices, n, h):
        return list(prices[-n:]), [prices[-1]] * h

    rows = series_factory()
    result = forecast(Symbol.AAPL, "snapshot", rows, horizon, model)
    assert result.validation == rows[-30:]
    assert result.model.mae == 0 and result.baseline.mae == 1
    assert len(result.future) == horizon
    assert result.future[0].day > rows[-1].day


def test_future_cannot_change_past(monkeypatch):
    monkeypatch.setattr("src.stocker.lstm.EPOCHS", 2)
    prices = [float(1000 + i) for i in range(1, 151)]
    original, _ = run(prices, 30, 7)
    prices[-1] = 2000
    modified, _ = run(prices, 30, 7)
    assert original == modified


def test_invalid_output(monkeypatch):
    monkeypatch.setattr("src.stocker.lstm.EPOCHS", 0)
    monkeypatch.setattr(
        "src.stocker.lstm.Stocker.forward",
        lambda self, x: torch.full((len(x),), float("nan")),
    )
    with pytest.raises(ArithmeticError):
        run(list(range(1, 151)), 30, 7)
