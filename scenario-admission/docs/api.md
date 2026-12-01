# API

Базовый адрес локально: `http://127.0.0.1:8080`.

## `POST /v1/scenarios/validate`

Параметр `mode`: `method` (по умолчанию), `baseline` или `both`.

Тело — документ сценария. Целиком его можно взять из `examples/linear-ok.json` и отправить как есть. Ниже только состав полей, этот фрагмент сам по себе неполный:

```json
{
  "name": "linear-ok",
  "operations": [
    {"id": "load", "role": "engineer", "writes": ["limits"], "resources": ["analyzer"]},
    {"id": "measure", "role": "operator", "reads": ["limits"], "writes": ["spectrum"], "resources": ["analyzer"]}
  ],
  "ports": [
    {"id": "limits", "version": "en55032-b", "dtype": "limit-line"}
  ],
  "roles": [
    {"id": "engineer", "operations": ["load"], "ports": ["limits"]}
  ],
  "resources": [{"id": "analyzer", "capacity": 1}],
  "dependencies": [{"before": "load", "after": "measure"}],
  "flows": [
    {
      "port": "limits",
      "writer": "load",
      "reader": "measure",
      "accepted_versions": ["en55032-b"],
      "dtype": "limit-line"
    }
  ],
  "expected": [
    {"operation": "measure", "port": "spectrum", "constraint": "спектр записан"}
  ]
}
```

Поля, без которых разбор не является сценарием: `name`, `operations`, `ports`, `roles`, `resources`, `dependencies`. У операции обязательны `id` и `role`. Необязательные части документа: `branches` (только `kind: xor`), `param_domains`, `flows`, `expected`, `forbidden_pairs`, а у операции — `reads`, `writes`, `resources`, `params`, `iteration`, `requires_before`.

Ответ 200:

```json
{
  "scenario": "linear-ok",
  "mode": "method",
  "reports": {
    "method": {
      "violations": [],
      "limitations": []
    }
  },
  "report_id": "uuid"
}
```

Элемент `violations`: `class_id` от 1 до 6, `class_name`, `locus`, `reason`, `layer`. Слой — `schema`, `structure`, `contract`, `graph`, `workflow` или `rules`.

Пустой список нарушений значит, что описание согласовано. Он не значит, что измерение физически верно.

## `GET /v1/reports/{report_id}`

Сохранённый отчёт. Неизвестный идентификатор — 404.

## `GET /stats`

Сервисные данные для healthcheck. Счётчик относится к уже завершённым запросам, поэтому текущий вызов `/stats` попадает в него со следующего запроса.

```json
{
  "service": "scenario-admission",
  "version": "0.1.0",
  "started_at": "2026-11-30T19:00:00+00:00",
  "requests": {
    "total": 4,
    "by_status": {"200": 3, "400": 1}
  }
}
```

## `GET /health`

Короткий признак, что процесс отвечает: `{"status": "ok"}`. Проверка живости контейнера ходит в `/stats`, а не сюда.

## `GET /metrics`

Те же счётчики в формате Prometheus: `admission_requests_total`, `admission_violations_total`, `admission_up`. Их забирает Prometheus, Grafana строит по ним доску «Допуск сценария».

Трассировки уходят по OTLP HTTP, если задан `APP_OTEL_ENDPOINT`. Пустое значение экспорт выключает.
