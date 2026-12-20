"""Данные, проверка входа и расчёт контрольных показателей."""

from collections.abc import Callable, Sequence
from datetime import date, timedelta
from enum import StrEnum
from math import isfinite
from statistics import mean
from typing import Literal, NamedTuple

import exchange_calendars as xc
from pydantic import BaseModel

from .stocker.lstm import run

HOLDOUT = 30
type Horizon = Literal[7, 30, 90]
type Source = Literal["snapshot", "live"]


class Symbol(StrEnum):
    """Доступные инструменты."""

    AAPL = "AAPL"
    NVDA = "NVDA"
    MSFT = "MSFT"
    GOOGL = "GOOGL"
    AMZN = "AMZN"
    TSLA = "TSLA"


class Point(NamedTuple):
    """Цена закрытия и дата торговой сессии."""

    day: date
    close: float


type Series = tuple[Point, ...]
type Model = Callable[[Sequence[float], int, int], tuple[list[float], list[float]]]


class Score(BaseModel):
    """Средняя абсолютная ошибка в долларах и процентах."""

    mae: float
    mape: float


class Forecast(BaseModel):
    """Согласованный снимок одного расчёта."""

    symbol: Symbol
    source: Source
    history: Series
    validation: Series
    future: Series
    model: Score
    baseline: Score


def score(actual: Sequence[float], predicted: Sequence[float]) -> Score:
    """Рассчитать MAE и MAPE Stocker по парам за одинаковые даты."""
    errors = [abs(a - p) for a, p in zip(actual, predicted, strict=True)]
    return Score(
        mae=round(mean(errors), 3),
        mape=round(mean(e / a for e, a in zip(errors, actual, strict=True)) * 100, 3),
    )


def validate(history: Series) -> None:
    """Отклонить короткие, повреждённые или неупорядоченные ряды."""
    if not 100 <= len(history) <= 600:
        raise ValueError("Ожидалось от 100 до 600 наблюдений")
    prior = date.min
    for day, close in history:
        if day <= prior or not isfinite(close) or close <= 0:
            raise ValueError("Проверьте даты и цены")
        prior = day


def sessions(last: date, count: int) -> list[date]:
    """Выбрать следующие торговые дни по календарю американских бирж."""
    start = last + timedelta(days=1)
    end = last + timedelta(days=count * 2 + 20)
    calendar = xc.get_calendar("XNYS", start=start.isoformat(), end=end.isoformat())
    return [day.date() for day in calendar.sessions[:count]]


def forecast(
    symbol: Symbol,
    source: Source,
    history: Series,
    horizon: Horizon,
    model: Model = run,
) -> Forecast:
    """Оценить качество на отложенном отрезке и построить прогноз."""
    validate(history)
    prices = [p.close for p in history]
    observed = prices[-HOLDOUT:]
    estimates, future = model(prices, HOLDOUT, horizon)
    return Forecast(
        symbol=symbol,
        source=source,
        history=history,
        validation=tuple(
            Point(p.day, round(v, 2))
            for p, v in zip(history[-HOLDOUT:], estimates, strict=True)
        ),
        future=tuple(
            Point(d, round(v, 2))
            for d, v in zip(sessions(history[-1].day, horizon), future, strict=True)
        ),
        model=score(observed, estimates),
        baseline=score(observed, prices[-HOLDOUT - 1 : -1]),
    )
