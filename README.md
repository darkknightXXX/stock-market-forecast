# Stocker

[![CI](https://github.com/darkknightXXX/stock-market-forecast/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/darkknightXXX/stock-market-forecast/actions/workflows/ci.yml)

Сервис прогнозирования цен закрытия акций AAPL, AMZN, GOOGL, MSFT, NVDA и TSLA на 7, 30 или 90 торговых сессий. Поддерживает сравнение с предыдущим закрытием по MAE и MAPE и экспорт в CSV.

**Стек** — Python, FastAPI, PyTorch, Docker Compose.

**Данные** — Yahoo Finance, USD. Локальный снимок охватывает период с 19.12.2024 по 18.12.2026. Онлайн-режим требует доступа к сети.

## Запуск

```sh
docker compose up -d --build --wait
```

[Приложение](http://127.0.0.1:8000/) · [API](http://127.0.0.1:8000/docs) · [Health](http://127.0.0.1:8000/health)

## Модель

Адаптация [Stocker LSTM](https://github.com/jcamiloangarita/stocker/tree/ed6adceb25e9b220ebfbf4bdcf967b10e8cd3148) на PyTorch. [Лицензия MIT исходной модели](src/stocker/LICENSE).
