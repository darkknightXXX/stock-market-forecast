"""Адаптеры снимков и дневных закрытий Yahoo Finance."""

import csv
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Protocol

import httpx
from pydantic import BaseModel

from .domain import Point, Series, Source, Symbol

ROOT = Path(__file__).resolve().parents[1]


class Provider(Protocol):
    """Порт получения истории."""

    def __call__(self, symbol: Symbol, source: Source) -> Series:
        """Получить дневные закрытия."""
        ...


class Quote(BaseModel):
    """Цены из chart API."""

    close: list[float | None]


class Indicators(BaseModel):
    """Набор рядов котировок."""

    quote: list[Quote]


class Metadata(BaseModel):
    """Идентификаторы ряда."""

    symbol: str
    currency: str


class Chart(BaseModel):
    """Один результат Yahoo Chart."""

    timestamp: list[int]
    indicators: Indicators
    meta: Metadata


def snapshot(symbol: Symbol) -> Series:
    """Прочитать фиксированный набор из каталога приложения."""
    path = ROOT / "data" / f"{symbol.value}.csv"
    with path.open(encoding="utf-8", newline="") as file:
        return tuple(
            Point(date.fromisoformat(row["date"]), float(row["close"]))
            for row in csv.DictReader(file)
        )


def live(symbol: Symbol) -> Series:
    """Выгрузить только завершённые дни, исключая текущий день UTC."""
    response = httpx.get(
        f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol.value}",
        params={"range": "2y", "interval": "1d"},
        timeout=8,
        headers={"User-Agent": "Mozilla/5.0 (Stocker university project)"},
    )
    response.raise_for_status()
    chart = Chart.model_validate(response.json()["chart"]["result"][0])
    if chart.meta.symbol != symbol or chart.meta.currency != "USD":
        raise ValueError("Не совпадают тикер или валюта")
    today = datetime.now(UTC).date()
    pairs = zip(chart.timestamp, chart.indicators.quote[0].close, strict=True)
    return tuple(
        Point(day, round(close, 2))
        for stamp, close in pairs
        if close is not None
        and (day := datetime.fromtimestamp(stamp, UTC).date()) < today
    )


def load(symbol: Symbol, source: Source) -> Series:
    """Выбрать источник явно, без молчаливой подмены данных."""
    return snapshot(symbol) if source == "snapshot" else live(symbol)
