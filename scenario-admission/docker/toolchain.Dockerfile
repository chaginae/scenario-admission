# План сборки 1. Образ с зафиксированным Python 3.12:
# ставит зависимости, гоняет автотесты и выкладывает артефакт (wheel).
FROM python:3.12-slim

WORKDIR /src
COPY . /src

RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir ".[dev]" \
    && pytest -q \
    && pip wheel --no-cache-dir --wheel-dir /artifacts /src

# Колесо сервиса — артефакт, который забирает второй план.
# Каталог /artifacts остаётся в образе scenario-admission-toolchain.
