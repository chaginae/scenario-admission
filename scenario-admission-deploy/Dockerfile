# План сборки 2. Чистый образ: колесо из плана 1, конфиг и параметры запуска.
# Каталог artifacts/ заполняет build-plans.ps1 из образа scenario-admission-toolchain.
FROM python:3.12-slim

WORKDIR /app
COPY artifacts/ /tmp/wheels/
RUN pip install --no-cache-dir --no-index --find-links=/tmp/wheels scenario-admission \
    && rm -rf /tmp/wheels

COPY configs/ /app/configs/
ENV APP_ENV=prod \
    APP_CONFIG_DIR=/app/configs \
    PYTHONDONTWRITEBYTECODE=1

EXPOSE 8080
HEALTHCHECK --interval=10s --timeout=3s --retries=5 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/stats')"
CMD ["python", "-m", "scenario_admission"]
