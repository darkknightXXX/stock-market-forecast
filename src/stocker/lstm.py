"""Stocker LSTM, порт с Keras на PyTorch по лицензии MIT.

Основа: jcamiloangarita/stocker, stocker/lstm.py и error.py,
ревизия ed6adceb25e9b220ebfbf4bdcf967b10e8cd3148.
"""

from collections.abc import Sequence

import numpy as np
import torch
from torch import nn

STEPS = 20
EPOCHS = 100
BATCH = 70


def get_lstm_input(data: torch.Tensor, steps: int = STEPS) -> torch.Tensor:
    """Сформировать пары из последовательности закрытий и следующей цены."""
    return data.unfold(0, steps + 1, 1).unsqueeze(-1)


class Stocker(nn.Module):
    """Однослойная сеть Stocker для прогноза следующей сессии."""

    def __init__(self) -> None:
        super().__init__()
        self.lstm = nn.LSTM(1, 50, batch_first=True)
        self.dropout = nn.Dropout(0.2)
        self.dense = nn.Linear(50, 1)

    def forward(self, inputs: torch.Tensor) -> torch.Tensor:
        """Получить один выход на окно по последнему скрытому состоянию."""
        output, _ = self.lstm(inputs)
        result: torch.Tensor = self.dense(self.dropout(output[:, -1]))
        return result.flatten()


def run(
    prices: Sequence[float], holdout: int, horizon: int
) -> tuple[list[float], list[float]]:
    """Обучить Stocker на префиксе и вернуть контрольные и будущие оценки.

    Args:
        prices: Последовательные цены от ранних к поздним.
        holdout: Размер контрольного хвоста для оценки на один шаг.
        horizon: Число рекурсивных шагов после последнего факта.

    Raises:
        ValueError: Для некорректного временного ряда.
        ArithmeticError: Если сеть вернула недопустимую цену.
    """
    if holdout < 1 or horizon < 1 or len(prices) <= holdout + STEPS:
        raise ValueError("Недостаточно данных для обучения")
    raw = np.asarray(prices, dtype=np.float64)
    if not np.isfinite(raw).all() or raw.min() <= 0:
        raise ValueError("Недопустимая цена")
    prefix = raw[:-holdout]
    low, span = float(prefix.min()), float(np.ptp(prefix))
    if span == 0:
        raise ValueError("Нет вариации в обучающем периоде")
    scaled = torch.tensor((raw - low) / span, dtype=torch.float32)
    samples = get_lstm_input(scaled)
    train = samples[:-holdout]
    torch.manual_seed(42)
    model = Stocker()
    optimizer = torch.optim.Adam(model.parameters(), lr=0.003)
    loss = nn.L1Loss()
    for _ in range(EPOCHS):
        shuffled = train[torch.randperm(len(train))]
        for start in range(0, len(train), BATCH):
            batch = shuffled[start : start + BATCH]
            optimizer.zero_grad()
            loss(model(batch[:, :-1]), batch[:, -1, 0]).backward()
            optimizer.step()
    model.eval()
    with torch.inference_mode():
        validation = model(samples[-holdout:, :-1])
        window = scaled[-STEPS:]
        future = []
        for _ in range(horizon):
            prediction = model(window.view(1, STEPS, 1))
            window = torch.cat((window[1:], prediction))
            future.append(prediction)
        values = torch.cat((validation, *future)).double().numpy() * span + low
    if not np.isfinite(values).all() or values.min() < 0.01:
        raise ArithmeticError("Модель вернула недопустимый прогноз")
    return values[:holdout].tolist(), values[holdout:].tolist()
