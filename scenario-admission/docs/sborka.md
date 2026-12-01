# Сборка, мониторинг, балансировка

Два каталога — два репозитория курса.

`scenario-admission` хранит исходники, тесты и описание. Его план сборки — `docker/toolchain.Dockerfile`. Образ на Python 3.12 ставит зависимости, запускает `pytest` и складывает колесо сервиса вместе с колёсами зависимостей в `/artifacts`.

`scenario-admission-deploy` хранит конфиг продакшена, nginx, Prometheus, Grafana и коллектор. Его `Dockerfile` ставит сервис только из этих колёс, без исходников и без компилятора, и кладёт рядом `configs/prod.yaml`. У каждой реплики свой SQLite в `/tmp/admission.db`.

Оба плана подряд, из корня `architectures`:

```powershell
.\build-plans.ps1
```

Скрипт требует Docker. Он копирует `/artifacts` из первого образа в `scenario-admission-deploy/artifacts` и собирает образ `scenario-admission`.

## Балансировка

Из каталога `scenario-admission-deploy`.

Оба экземпляра принимают запросы:

```powershell
docker compose --profile active-active up --build
```

Вход: `http://127.0.0.1:8080`. Nginx распределяет вызовы между `app-a` и `app-b`.

Один рабочий и один запасной (`backup` у второго сервера):

```powershell
docker compose --profile active-passive up --build
```

Вход: `http://127.0.0.1:8081`. Пока первый экземпляр отвечает, второй не получает трафик.

Оба профиля сразу поднимать не нужно: это два режима, а не один стенд.

Проверка живости реплики — `GET /stats`. Пока ответ не 200, nginx экземпляр не получает.

## Мониторинг

```powershell
docker compose --profile active-active --profile monitoring up --build
```

- коллектор OpenTelemetry слушает OTLP HTTP на порту 4318 внутри сети и пишет трассы в свой журнал;
- Prometheus снаружи на порту 9090, снимает `/metrics` с обеих реплик;
- Grafana на порту 3000, пользователь `admin`, пароль `admin`, доска «Допуск сценария» подставляется сама.

Пароль стендовый. Для чужой машины его меняют переменной `GF_SECURITY_ADMIN_PASSWORD` в `docker-compose.yml`.

Доска читает скорость запросов по кодам, скорость нарушений по классам и число реплик, с которых Prometheus видит `admission_up`.
