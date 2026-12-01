---
marp: true
lang: ru
paginate: true
title: Пять работ курса. Техническая презентация сервиса допуска
style: |
  section { font-size: 23px; }
  section.small { font-size: 18px; }
  h1 { font-size: 34px; }
  h2 { font-size: 28px; }
  code { font-size: 0.82em; }
---

<!-- Слайды Marp. Схема правится в блоке mermaid.
     Preview / Markdown вверху редактора. -->

# Пять работ курса
## Техническое соответствие сервиса допуска

Курс «Современные архитектуры», файл `Zadania_na_kurs_Sovremennye_arkhitektury_2026.pdf`.

Один сервис закрывает все пять работ. Версия пакета `0.1.0`. Имя `scenario-admission`.

Код: каталог `scenario-admission`. Поставка: каталог `scenario-admission-deploy`.

---

<!-- _class: small -->

## Что требует PDF

| № | Формулировка задания | Чем закрыто |
| --- | --- | --- |
| 1 | Задача сервиса, техническое описание, документация, стек, API | `README.md`, `docs/tehnicheskoe-opisanie.md`, `docs/api.md`, `pyproject.toml` |
| 2 | Код, API целиком, конфиги dev / test / prod, модульные тесты, клиент | `src/scenario_admission`, `configs/*.yaml`, `tests/`, `scenario-client` |
| 3 | Два связанных плана сборки. Первый в контейнере с нужными инструментами собирает артефакт и гоняет автотесты. Второй из другого репозитория собирает образ с сервисом, конфигами и параметрами деплоя | `docker/toolchain.Dockerfile`, `build-plans.ps1`, `scenario-admission-deploy/Dockerfile` |
| 4 | HTTP-метод `stats`: версия, число и коды запросов, дата запуска. Он же для healthcheck. Коллектор OpenTelemetry, Prometheus, Grafana | `GET /stats`, `GET /metrics`, каталог `monitoring` |
| 5 | Балансировка active/active и active/passive | `nginx/active-active.conf`, `nginx/active-passive.conf`, профили compose |

Дальше каждый номер разобран по файлам и поведению, а не по названию папки.

---

<!-- _class: small -->

## Работа 1. Задача сервиса

Сервис принимает JSON ещё не запущенного сценария эксперимента и возвращает список нарушений. Запуск опыта, прибор и LabVIEW в этот сервис не входят.

Нарушение — объект из пяти полей: `class_id` от 1 до 6, `class_name`, `locus`, `reason`, `layer`.

Слои и классы, которые они имеют право ставить:

| Слой | Файл | Классы |
| --- | --- | --- |
| `schema`, `structure` | `model.py`, `schema.py` | только 1, и после них конвейер останавливается |
| `contract` | `evaluate.py` | 2, 4, 6 |
| `graph` | `evaluate.py`, NetworkX | 3 и часть 5 |
| `workflow` | `workflow.py` | 5: тупик, мёртвый переход, грязный или недостижимый выход |
| `rules` | `evaluate.py`, только режим `baseline` | петля на себя и запрещённая пара |

Режимы запроса: `method`, `baseline`, `both`. В `both` два отчёта лежат рядом, чтобы сравнение с базовой линией было одним вызовом.

---

<!-- _class: small -->

## Работа 1. Стек и границы зависимостей

`pyproject.toml`, Python `>=3.11`. Образ сборки фиксирует **Python 3.12**.

| Пакет | Нижняя граница | Зачем |
| --- | --- | --- |
| fastapi | 0.115 | HTTP и OpenAPI |
| uvicorn | 0.32 | процесс в контейнере |
| jsonschema | 4.23 | Draft 2020-12 |
| networkx | 3.2 | граф зависимостей и циклы |
| pyyaml | 6 | конфиги окружений |
| prometheus-client | 0.21 | `/metrics` |
| opentelemetry-sdk и экспортёр OTLP HTTP | 1.27 | трассы в коллектор |
| opentelemetry-instrumentation-fastapi | 0.48b0 | спаны на каждый запрос |

Тестовые зависимости не попадают во второй образ: `pytest`, `httpx`, `pyinstaller` лежат в `[project.optional-dependencies] dev`.

Точки входа: `scenario-admission` запускает сервис, `scenario-client` — клиент. Оба объявлены в `[project.scripts]`.

Сеть Петри считается в `workflow.py` обходом разметок, лимит `marking_limit` по умолчанию 20 000. Отдельный пакет PM4Py в образ не ставится: правило то же, зависимость сборки от него нет.

---

<!-- _class: small -->

## Работа 1. Документы

| Файл | Что в нём обязано быть по работе 1 |
| --- | --- |
| `README.md` | задача, соответствие пяти работам, команды локального запуска и клиента |
| `docs/tehnicheskoe-opisanie.md` | модель, слои, когда конвейер обрывается, SQLite, коды 200 и 400 |
| `docs/api.md` | методы, поля документа, форма ответа, `/stats` |
| `docs/sborka.md` | два плана, команды compose, порты стенда |
| `GET /docs` | живая схема OpenAPI, её собирает FastAPI из кода, а не из отдельного yaml |

Обязательные поля документа: `name`, `operations`, `ports`, `roles`, `resources`, `dependencies`. У операции обязательны `id` и `role`. У порта — `id`, `version`, `dtype`. У ресурса — `id` и `capacity` не меньше 1.

`additionalProperties: false`. Неизвестное поле — класс 1, слой `schema`, не молчаливый пропуск. Сообщений схемы в одном ответе не больше 30.

Необязательные части: `branches` со значением `xor`, `param_domains`, `flows`, `expected`, `forbidden_pairs`.

---

<!-- _class: small -->

## Работа 1. Контракт HTTP

Базовый адрес локально `http://127.0.0.1:8080`. На стенде с балансировкой снаружи тот же путь, но порт принадлежит Nginx.

| Метод и путь | Успех | Ошибка |
| --- | --- | --- |
| `GET /` | имя, версия, ссылки на `/stats`, `/docs` и validate | — |
| `POST /v1/scenarios/validate?mode=` | 200 и отчёт, даже если в сценарии есть нарушения | 400, если тело не JSON или `mode` не из трёх значений |
| `GET /v1/reports/{report_id}` | сохранённый JSON плюс `report_id` | 404 |
| `GET /stats` | версия, `started_at`, `requests.total`, `requests.by_status` | — |
| `GET /health` | `{"status":"ok"}` | — |
| `GET /metrics` | текст Prometheus | — |

Тело validate читается как сырой JSON через `request.json()`, а не как модель FastAPI. Иначе не-объект стал бы чужим 422 и не попал бы в класс 1.

Клиент: `python -m scenario_admission.client validate путь.json --mode both --base-url http://127.0.0.1:8080`. Код выхода 0, если у метода нет нарушений. Код 2, если есть. Обрыв сети печатает тело ответа и завершает процесс.

---

## Работа 2. Из каких модулей состоит процесс

```mermaid
flowchart LR
  main["main.py uvicorn"] --> app["app.py create_app"]
  app --> cfg["config.py"]
  app --> stats["stats.py"]
  app --> store["store.py SQLite"]
  app --> ev["evaluate.py"]
  ev --> model["model.py и schema.py"]
  ev --> wf["workflow.py"]
```

`main` не создаёт глобальное приложение при импорте тестов. Тесты вызывают `create_app(load_settings())` сами.

`evaluate` чистая: ей не нужны сеть и база. HTTP-слой после неё пишет отчёт в SQLite и увеличивает счётчик нарушений. Так модульные тесты логики не поднимают сервер.

Каталог `src/scenario_admission` ставится как пакет. `pytest` видит его через `pythonpath = ["src"]` в `pyproject.toml`.

---

<!-- _class: small -->

## Работа 2. Конвейер `evaluate`

Порядок фиксирован и покрыт тестами.

```mermaid
flowchart TD
  body["JSON"] --> schema["Draft202012Validator"]
  schema -- "ошибка схемы" --> only1["Только класс 1"]
  schema --> refs["Уникальные id и живые ссылки"]
  refs -- "битая ссылка" --> only1
  refs --> whole["Целая модель"]
  whole --> contracts["Контракты"]
  whole --> nx["Граф NetworkX"]
  whole --> net["Разметки сети"]
  contracts --> pack["Убрать дубли и отсортировать"]
  nx --> pack
  net --> pack
```

Сортировка ответа: класс, место, текст, слой. Одинаковые четвёрки схлопываются.

Если разбор умер на классе 1, и `method`, и `baseline` получают один и тот же список. Иначе методу отдаются контракты, граф и сеть, а базе только `_rules`: петля `before == after` и запрещённая пара операции с типом порта.

Узел графа в коде называется слоем `graph`. На схеме он назван `nx`: слово `graph` Mermaid считает началом новой диаграммы.

---

<!-- _class: small -->

## Работа 2. Три конфига

`load_settings` читает `configs/{APP_ENV}.yaml`. Каталог: `APP_CONFIG_DIR`, иначе `./configs`, иначе первый родитель, где есть `dev.yaml`.

| Ключ | dev | test | prod в коде | prod в образе |
| --- | --- | --- | --- | --- |
| host | 127.0.0.1 | 127.0.0.1 | 0.0.0.0 | 0.0.0.0 |
| port | 8080 | 8081 | 8080 | 8080 |
| log_level | debug | warning | info | info |
| sqlite_path | data/dev.db | data/test.db | data/prod.db | /tmp/admission.db |
| otel_endpoint | пусто | пусто | пусто | пусто |
| marking_limit | 20000 | 20000 | 20000 | 20000 |

Переменные перекрывают файл, только если они заданы: `APP_HOST`, `APP_PORT`, `APP_LOG_LEVEL`, `APP_SQLITE`, `APP_OTEL_ENDPOINT`, `APP_MARKING_LIMIT`. Пустая `APP_OTEL_ENDPOINT` выключает экспорт. Непустая без хвоста `/v1/traces` получает этот хвост в `app.py`.

Образ копирует `scenario-admission-deploy/configs/prod.yaml`, не файл из репозитория кода. Так второй репозиторий владеет параметрами деплоя, как просит третья работа.

---

<!-- _class: small -->

## Работа 2. Что именно держат тесты

В контейнере первого плана гоняется тот же `pytest -q`. На сборке стенда было `20 passed`.

Логика, `tests/test_evaluate.py`:

- чистый `examples/linear-ok.json` без нарушений;
- битая схема даёт только класс 1 и слой `schema`;
- ссылка на несуществующий ресурс — только класс 1, без класса 4;
- чужая версия потока — класс 2 у метода и пустая база;
- параметр вне домена — класс 2;
- петля на себя видна и методу, и базе;
- цикл из трёх операций виден только методу;
- итерация с `exit_condition` не даёт класс 3, но пишет limitation;
- роль без права на операцию — класс 4 только у метода;
- два параллельных шага с одним ресурсом в одном порядке — не тупик;
- крест `generator`/`analyzer` — класс 5 и ничего кроме него;
- ожидание не у завершающей операции и чтение без предшествующей записи — класс 6;
- ветка `xor` без нарушений;
- `evaluate` не меняет входной словарь.

API, `tests/test_api.py`: два `GET /health` дают в следующем `/stats` total 2 и код 200; validate пишет отчёт и `GET /v1/reports/{id}` его читает; плохой `mode` — 400; `/metrics` содержит оба счётчика; клиент печатает stats и возвращает код 2, если в отчёте есть нарушения.

---

<!-- _class: small -->

## Работа 2. Клиент и журнал

Клиент на стандартном `urllib`, без отдельного HTTP-фреймворка. Файл читается как UTF-8 JSON и уходит с `Content-Type: application/json`.

Команды:

```text
scenario-client --base-url http://127.0.0.1:8080 stats
scenario-client validate examples/linear-ok.json --mode method
```

`ReportStore` в `store.py` держит одно соединение SQLite с `check_same_thread=False` и замком. Таблица:

```text
reports(id text primary key, created_at text, scenario_name text, mode text, body text)
```

`id` — UUID. В сохранённое тело идентификатор не вшивается до ответа: `GET` добавляет `report_id` из ключа строки. Каталог файла создаётся при открытии, для `:memory:` каталог не нужен. В проде образ пишет в `/tmp/admission.db`, у каждой реплики свой файл. Общая база на active/active не используется.

При остановке процесса `lifespan` закрывает соединение.

---

## Работа 3. Два репозитория и два плана

Задание: первый план компилирует артефакт в контейнере с нужной версией инструментов и запускает автотесты. Второй план стартует после первого и собирает образ из артефакта, конфигов и параметров деплоя другого репозитория.

```mermaid
flowchart LR
  repo1["scenario-admission"] --> plan1["toolchain Python 3.12"]
  plan1 --> tests["pytest"]
  tests --> art["/artifacts wheels"]
  art --> copy["docker cp"]
  copy --> plan2["runtime image"]
  repo2["scenario-admission-deploy configs"] --> plan2
  plan2 --> cmd["python -m scenario_admission"]
```

Связка планов — `build-plans.ps1` в корне `architectures`. Он не идёт дальше, если `docker build` первого образа вернул не ноль.

Артефакт — каталог колёс, не исходное дерево. Второй Dockerfile делает `pip install --no-index`: без сети и без каталога `src`.

---

<!-- _class: small -->

## Работа 3. Первый план построчно

Файл `scenario-admission/docker/toolchain.Dockerfile`.

```text
FROM python:3.12-slim
WORKDIR /src
COPY . /src
RUN pip install --upgrade pip
 && pip install ".[dev]"
 && pytest -q
 && pip wheel --wheel-dir /artifacts /src
```

`COPY` идёт после `.dockerignore`: в контекст не попадают `.venv`, кэши pytest, `dist`, `build`. Тесты в контексте нужны, иначе `pytest` внутри образа нечего запускать.

`pip wheel /src` кладёт в `/artifacts` колесо самого пакета и колёса зависимостей из основного списка. Dev-зависимости в этот каталог не складываются: они уже стоят в toolchain-образе ради pytest и в рантайм не копируются.

Образ тегируется `scenario-admission-toolchain`. Скрипт делает `docker create`, `docker cp ${id}:/artifacts/.` в `scenario-admission-deploy/artifacts`, затем `docker rm`. Каталог `artifacts/` в deploy-репозитории в git не коммитится.

Если pytest падает, слой `RUN` не собирается и второго плана нет. Это и есть «сразу после успешного завершения первого плана».

---

<!-- _class: small -->

## Работа 3. Второй план и слово «бинарник» из PDF

PDF говорит про бинарный файл. Сервис написан на Python, потому что так зафиксирован стек НИР: JSON Schema, NetworkX, FastAPI. Артефакт первого плана — колесо `scenario_admission-0.1.0` плюс колёса зависимостей. Второй образ запускает установленный пакет командой `python -m scenario_admission`.

`scenario-admission-deploy/Dockerfile`:

```text
FROM python:3.12-slim
WORKDIR /app
COPY artifacts/ /tmp/wheels/
RUN pip install --no-cache-dir --no-index --find-links=/tmp/wheels scenario-admission
COPY configs/ /app/configs/
ENV APP_ENV=prod APP_CONFIG_DIR=/app/configs
EXPOSE 8080
HEALTHCHECK CMD python urllib /stats
CMD ["python", "-m", "scenario_admission"]
```

`--no-index` запрещает скачивать пакеты с PyPI. Если колеса не хватит, сборка упадёт, а не подтянет другую версию.

`PyInstaller` есть в dev-зависимостях, но в обязательный `RUN` не входит: один файл с uvicorn и скрытыми импортами на защите лабораторной легко оказывается нерабочим. Запускаемый артефакт — колесо, поставленное в чистый образ без исходников и без pytest.

Healthcheck образа: интервал 10 с, таймаут 3 с, 5 попыток. Тот же вызов повторен в compose со `start_period` 15 с.

---

<!-- _class: small -->

## Работа 3. Что делает `build-plans.ps1`

Из корня `architectures`:

```text
docker build -f scenario-admission/docker/toolchain.Dockerfile -t scenario-admission-toolchain scenario-admission
docker create scenario-admission-toolchain
docker cp <id>:/artifacts/. scenario-admission-deploy/artifacts
docker rm <id>
docker build -f scenario-admission-deploy/Dockerfile -t scenario-admission scenario-admission-deploy
```

На уже собранном стенде первый план закончился `20 passed, 1 warning`. Предупреждение — устаревший импорт `starlette.testclient`. На классы нарушений оно не влияет.

Второй план поставил пакет из `/tmp/wheels` и назвал образ `scenario-admission:latest`. Compose для `app-a` указывает тот же Dockerfile, поэтому `--build` пересобирает рантайм из уже скопированных колёс. `app-b` образ не собирает, а берёт тег `scenario-admission`.

Исходники во второй образ не копируются. Конфиг, который видит процесс, — `APP_CONFIG_DIR=/app/configs` из deploy-репозитория.

---

<!-- _class: small -->

## Работа 4. Контракт `GET /stats`

Задание: по HTTP отдать версию, число и коды обработанных запросов и дату запуска. Этот ответ используется для healthcheck.

Тело:

```json
{
  "service": "scenario-admission",
  "version": "0.1.0",
  "started_at": "2026-11-30T20:00:45+00:00",
  "requests": { "total": 2, "by_status": { "200": 2 } }
}
```

`started_at` ставится в конструкторе `RequestStats` в момент `create_app`, в UTC, один раз на процесс. Перезапуск реплики меняет дату. Вторая реплика имеет свою дату.

Счётчик растёт в middleware **после** `call_next`. Поэтому ответ `/stats` не содержит сам себя: обработчик уже сформировал JSON, а запись кода произойдёт, когда ответ уйдёт. Следующий запрос видит предыдущий `/stats`. Тест делает два `/health` и только потом `/stats`, ожидая total 2.

Исключение до ответа пишется как 500 и в память, и в Prometheus, затем пробрасывается дальше.

Коды — строки: `"200"`, `"400"`, `"404"`, `"500"`. Словарь в снимке отсортирован по коду.

---

<!-- _class: small -->

## Работа 4. Prometheus

`/metrics` отдаёт реестр, созданный внутри `create_app`, не глобальный `REGISTRY`. Иначе повторное создание приложения в тестах падало бы на повторной регистрации метрик.

| Метрика | Тип | Метки | Смысл |
| --- | --- | --- | --- |
| `admission_requests_total` | counter | `status` | те же коды, что в `/stats` |
| `admission_violations_total` | counter | `class_id` | нарушения отчёта метода, иначе базы |
| `admission_up` | gauge | нет | всегда 1, пока процесс жив |

Нарушения увеличиваются до записи в SQLite, по списку, который ушёл в ответ. Режим `both` не удваивает классы: берётся отчёт метода.

Prometheus в `monitoring/prometheus.yml` снимает цель каждые 5 секунд:

```text
job_name: scenario-admission
metrics_path: /metrics
targets: app-a:8080, app-b:8080
```

Снаружи Prometheus опубликован как `9090`. Реплики свои порты наружу не отдают: сбор идёт по сети compose `admission`. На прогоне оба target были `up`.

---

<!-- _class: small -->

## Работа 4. OpenTelemetry

Экспорт включается только если `otel_endpoint` непустой. Локальные yaml оставляют его пустым, чтобы процесс без коллектора не пытался слать трассы. Compose задаёт репликам `APP_OTEL_ENDPOINT=http://otel-collector:4318`.

Цепочка в `_setup_tracing`:

1. `Resource` с `service.name=scenario-admission` и `service.version` из пакета.
2. `TracerProvider`.
3. `BatchSpanProcessor` и `OTLPSpanExporter` на HTTP.
4. `FastAPIInstrumentor.instrument_app`.

Коллектор — образ `otel/opentelemetry-collector:0.114.0`, конфиг `monitoring/otel-collector.yaml`. Приёмник OTLP HTTP слушает `0.0.0.0:4318`. Пайплайн один: traces в экспортёр `debug`. В журнал пишется число spans. После старта стенда такие строки были, значит реплики до коллектора дошли.

Трассы в Prometheus не превращаются. Доска Grafana читает `/metrics` реплик, не коллектор. Коллектор на этой версии стенда — приёмник и журнал трасс, как просит пункт про подключение collector.

---

<!-- _class: small -->

## Работа 4. Grafana

Образ `grafana/grafana:11.3.1`. Порт `3000`. Логин стенда `admin` / `admin`, переменные `GF_SECURITY_ADMIN_USER` и `GF_SECURITY_ADMIN_PASSWORD`.

Провижининг, без ручного клика в UI:

- `provisioning/datasources/prometheus.yaml` — источник Prometheus, uid `prometheus`, URL `http://prometheus:9090`;
- `provisioning/dashboards/dashboards.yaml` — файловый провайдер каталога `/var/lib/grafana/dashboards`;
- `dashboards/admission.json` — доска «Допуск сценария», обновление 5 секунд.

Три панели:

- `sum by (status) (rate(admission_requests_total[1m]))` — запросы по кодам;
- `sum by (class_id) (rate(admission_violations_total[1m]))` — нарушения по классам;
- `count(admission_up)` — сколько реплик Prometheus ещё видит.

`GET /api/health` Grafana на прогоне ответил 200. Доска появляется вместе с контейнером, потому что json смонтирован в образный каталог, а не создан руками в базе Grafana.

---

## Работа 5. Active/active

Файл `nginx/active-active.conf`. Образ `nginx:1.27-alpine`. Снаружи порт **8080**, внутри Nginx слушает 80.

```mermaid
flowchart LR
  client["клиент :8080"] --> ngx["Nginx upstream admission"]
  ngx --> a["app-a:8080"]
  ngx --> b["app-b:8080"]
```

Оба `server` в `upstream` без флага `backup`. Nginx раздаёт запросы по кругу. Для каждого запроса проксируются `Host` и `X-Forwarded-For`.

Реплики в одной сети `admission` и с одним образом. Различаются только именем контейнера и своим файлом `/tmp/admission.db`. Счётчики `/stats` у них независимы: healthcheck бьёт в `127.0.0.1:8080` внутри контейнера и видит только эту реплику.

Пока healthcheck не стал healthy, сервис `nginx-active` не стартует: в compose стоит `depends_on` с `condition: service_healthy` на обе реплики.

---

<!-- _class: small -->

## Работа 5. Active/passive

Файл `nginx/active-passive.conf`. Снаружи порт **8081**, чтобы режим можно было поднять отдельно от 8080.

```mermaid
flowchart LR
  client["клиент :8081"] --> ngx["Nginx"]
  ngx --> a["app-a рабочий"]
  ngx -.-> b["app-b backup"]
```

Отличие от первого файла — одна директива:

```text
server app-a:8080;
server app-b:8080 backup;
```

`backup` в открытом Nginx значит: второй адрес не получает трафик, пока первый считается живым. Когда `app-a` перестаёт принимать соединения, Nginx переключается на `app-b`. Отдельного кластерного менеджера нет. Режим сделан средствами upstream, как и просит пятая работа.

Оба режима используют одни и те же `app-a` и `app-b`. Вместе профили `active-active` и `active-passive` лучше не включать: это два входа, а не один стенд. Профили compose как раз позволяют поднять один режим.

Проверка живости для переключения и для старта Nginx — снова `GET /stats`, не отдельный агент.

---

<!-- _class: small -->

## Как профили compose складывают работы 4 и 5

`docker-compose.yml` в deploy-репозитории. Сервис без нужного профиля не создаётся.

| Профиль | Что поднимается | Порты снаружи |
| --- | --- | --- |
| `active-active` | app-a, app-b, nginx-active | 8080 |
| `active-passive` | app-a, app-b, nginx-passive | 8081 |
| `monitoring` | те же реплики, otel-collector, prometheus, grafana | 9090 и 3000 |

Реплики входят во все три профиля. Команда, которой поднимался проверенный стенд:

```text
docker compose --profile active-active --profile monitoring up -d --build
```

Остановка:

```text
docker compose --profile active-active --profile monitoring down
```

`down` удаляет контейнеры и сеть. Образ `scenario-admission` остаётся, следующий `up` не обязан заново качать Python.

Переменные реплик на стенде: `APP_ENV=prod`, `APP_CONFIG_DIR=/app/configs`, `APP_OTEL_ENDPOINT=http://otel-collector:4318`. Без профиля `monitoring` коллектор не запущен, но реплики всё равно стартуют: ошибки экспорта OTLP пишутся в журнал и не роняют проверку сценария.

---

<!-- _class: small -->

## Что уже было проверено на машине

Docker Desktop 4.100.1, engine 29.9.3. Оба плана собрались. Стенд был поднят профилями `active-active` и `monitoring`, затем остановлен.

| Проверка | Наблюдение |
| --- | --- |
| pytest внутри toolchain | 20 passed, 1 warning про testclient |
| `GET /stats` через Nginx :8080 | сервис, версия 0.1.0, `started_at` |
| `examples/linear-ok.json`, method | пустой список нарушений |
| `examples/resource-deadlock.json`, both | у метода один класс 5, слой `workflow`; у базы пусто |
| Prometheus targets | `app-a:8080` и `app-b:8080` в состоянии up |
| Grafana `/api/health` | 200 |
| журнал коллектора 0.114.0 | строки `Traces` с ненулевым числом spans |

Этого достаточно, чтобы закрыть формулировки пяти работ: описание и API, реализация с тестами и клиентом, два плана сборки, `stats` вместе с коллектором и доской, два режима upstream.

Повторный подъём не требует заново объяснять метод. Метод остаётся в `evaluate.py`. Стенд только доставляет этот вызов так, как просит курс.
