# Stocker · Прогноз котировок

[![CI](https://github.com/darkknightXXX/stock-market-forecast/actions/workflows/ci.yml/badge.svg?branch=develop)](https://github.com/darkknightXXX/stock-market-forecast/actions/workflows/ci.yml)

Вариант 2. Веб-приложение на Python и FastAPI строит прогноз цен закрытия для AAPL, NVDA, MSFT, GOOGL, AMZN и TSLA. Пользователь выбирает горизонт в 7, 30 или 90 торговых сессий, сравнивает однодневный прогноз с фактом и скачивает CSV. Учебная модель может ошибаться и не предназначена для принятия инвестиционных решений.

![График Stocker и проверка на отложенных данных](docs/dashboard.png)

## Запуск в Docker

Из корня репозитория при работающем Docker с Linux-контейнерами выполните

```sh
docker compose up -d --build --wait
```

[Открыть приложение](http://127.0.0.1:8000/) · [Документация API](http://127.0.0.1:8000/docs) · [Проверка сервера](http://127.0.0.1:8000/health)

Для первой сборки нужен интернет. Снимки входят в образ. Первый расчёт по каждому тикеру занимает несколько секунд. Повторный выбор горизонта использует кэш. Для остановки выполните `docker compose down`, для просмотра журнала — `docker compose logs -f`. Для вывода спанов OpenTelemetry задайте переменную окружения TRACE_CONSOLE=1 перед запуском Compose.

## Локальная разработка

Требуются Python 3.12–3.14 и uv. Проверенная версия Python — 3.13. Команды для PowerShell или терминала Linux после установки uv и добавления в PATH

```sh
uv sync --frozen
uv run pre-commit install
uv run uvicorn src.main:app --host 127.0.0.1 --port 8000
```

Если порт уже занимает контейнер, остановите его или замените 8000 на 8001. Для коммитов активируйте окружение через `.venv\\Scripts\\Activate.ps1` в PowerShell или `source .venv/bin/activate` в Bash.

## Пример API

```python
import httpx

response = httpx.post(
    "http://127.0.0.1:8000/api/forecast",
    json={"symbol": "MSFT", "horizon": 7, "source": "snapshot"},
    timeout=60,
)
response.raise_for_status()
forecast = response.json()
assert len(forecast["future"]) == 7
```

`history`, `validation` и `future` содержат пары [дата ISO, цена в USD]. В `model` и `baseline` находятся MAE и MAPE за последние 30 сессий. Режим `live` зависит от доступности Yahoo Finance. При ошибке 502 переключитесь на `snapshot`. Ответ 422 означает неверный запрос, 503 — занятость или ошибку расчёта.

## Проверки

```sh
uv run pre-commit run --all-files
uv run black --check src tests
uv run pylint src
uv run mypy --strict src
uv run python -m pytest -m "not container" --cov --cov-report=term-missing
docker build -t stocker-itz:local .
uv run python -m pytest -m container
```

Для Testcontainers нужен доступ к Docker. В Windows при проблемах с подключением Ryuk можно запустить тест с `$env:TESTCONTAINERS_RYUK_DISABLED="true"`. Тест завершает контейнер через контекстный менеджер. В CI отчёт покрытия доступен как артефакт, образ сохраняется после успешной проверки main.

## Материалы

[Pull request с обоснованием решений](https://github.com/darkknightXXX/stock-market-forecast/pull/1)

- [ТЗ](docs/TASK.md) и [архитектура с диаграммами](docs/DESIGN.md)
- [Отчёт и результаты](docs/REPORT.md), [план выступления и вопросы](docs/DEFENSE.md)
- [Режим защиты в браузере](http://127.0.0.1:8000/static/defense.html)
- [Снимки и источник цен](data/README.md)
- [Исходный Stocker](https://github.com/jcamiloangarita/stocker/tree/ed6adceb25e9b220ebfbf4bdcf967b10e8cd3148) и [лицензия MIT](src/stocker/LICENSE). В проекте используется адаптация LSTM на PyTorch CPU.

Разработка идёт в feature/forecast, feature/backend, feature/frontend, feature/docker, feature/tests и feature/docs. Разделы последовательно объединяются в develop. Общий pull request из develop в main содержит обоснование изменений и результаты проверок.
