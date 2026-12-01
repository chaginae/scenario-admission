# Сервис допуска сценария

Микросервис принимает JSON-описание ещё не запущенного эксперимента и возвращает нарушения до запуска. Это внешняя граница метода из технического обоснования НИР: вызов не входит в метод, метод остаётся проверкой модели.

Проверка ищет шесть классов ошибок:

1. структура и ссылки;
2. данные, версии и параметры;
3. порядок и зависимости;
4. роли;
5. блокировка и достижимость;
6. пред-, постусловия и ожидаемый результат.

Режим `method` гоняет контракты, граф и workflow-сеть. Режим `baseline` — схема и локальные правила (петля и запрещённая пара «операция — тип порта»). Режим `both` возвращает оба отчёта. Неразрешённая ссылка обрывает разбор: в ответе только класс 1.

## Соответствие работам курса

| Работа | Где лежит |
| --- | --- |
| 1. Задача, стек, API | этот файл и `docs/` |
| 2. Код, конфиги, тесты, клиент | `src/scenario_admission`, `configs/`, `tests/`, команда `scenario-client` |
| 3. Два плана сборки | `docker/toolchain.Dockerfile` и репозиторий `../scenario-admission-deploy` |
| 4. `GET /stats`, OpenTelemetry, Prometheus, Grafana | `app.py`, каталог `monitoring` во втором репозитории |
| 5. active/active и active/passive | `scenario-admission-deploy/nginx` |

## Стек

Python 3.11+, FastAPI, JSON Schema, NetworkX, SQLite, Prometheus client, OpenTelemetry. Сеть Петри считается своим обходом разметок: так проверка не зависит от версии PM4Py, а правило то же, что в записке. Ресурс — место с числом фишек, равным ёмкости; операция забирает их по порядку списка и возвращает, если ресурс не расходный.

Конфиги окружений: `configs/dev.yaml`, `configs/test.yaml`, `configs/prod.yaml`. Выбор — переменная `APP_ENV`. Поверх файла читаются `APP_HOST`, `APP_PORT`, `APP_SQLITE`, `APP_LOG_LEVEL`, `APP_OTEL_ENDPOINT`, `APP_MARKING_LIMIT`, `APP_CONFIG_DIR`.

## Локальный запуск

Из каталога `scenario-admission`:

```powershell
python -m pip install -e ".[dev]"
python -m pytest -q
$env:APP_ENV = "dev"
python -m scenario_admission
```

Сервис слушает `http://127.0.0.1:8080`. Описание вызова — `http://127.0.0.1:8080/docs`.

Клиент:

```powershell
python -m scenario_admission.client validate examples/linear-ok.json
python -m scenario_admission.client validate examples/resource-deadlock.json
python -m scenario_admission.client stats
```

Код возврата клиента: 0, если выбранный отчёт без нарушений, 2, если нарушения есть.

Сборка двух планов и стенд с балансировкой описаны в `docs/sborka.md`. На машине без Docker локально работают тесты и процесс `python -m scenario_admission`.
