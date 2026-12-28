# Freight Platform — платформа грузоперевозок

**Freight Platform** — учебная программная система для организации автомобильных грузоперевозок по России. Платформа позволяет заказчикам сравнивать предложения транспортных компаний, рассчитывать стоимость доставки, оформлять заказы и отслеживать их выполнение.

- **Команда:** Моисеенко Дмитрий Владимирович ([@Flrence](https://github.com/Flrence)), Закутаев Денис Максимович ([@student-politexa](https://github.com/student-politexa)).
- **Курс:** Технологии разработки программных систем, ОмГТУ, 09.03.01.
- **Предметная область:** организация городских и междугородних грузоперевозок.

## О проекте

Платформа объединяет заказчиков, перевозчиков, водителей и администратора системы.

Основные возможности:

- Расчёт стоимости перевозки по расстоянию, типу и массе груза.
- Поиск и выбор подходящего перевозчика.
- Оформление заказов и фиксация согласованной цены; денежные расчёты вне MVP.
- Управление автопарком, водителями и назначениями.
- Отслеживание статусов доставки и уведомления.
- Подтверждение доставки и разбор споров без денежных операций.

Заказчики, перевозчики и администраторы используют веб-приложение, водители — Android-приложение.

Подробные требования и границы MVP описаны в [docs/requirements.md](docs/requirements.md).

## Как запустить

### Локально

Нужны Git и `uv`. Версия Python закреплена в `.python-version`; при необходимости `uv` скачает её сам. Из корня репозитория подготовьте настройки: `cp .env.example .env` (в PowerShell — `Copy-Item .env.example .env`). Если `.env` уже настроен, не перезаписывайте его.

```sh
uv sync --locked
uv run python -m freight_platform
```

Откройте [проверку живости](http://localhost:8080/health), [версию и среду](http://localhost:8080/version) или [Swagger UI](http://localhost:8080/docs). Для назначения укажите в `DATABASE_URL` доступную БД PostgreSQL 17 и предварительно выполните `uv run --locked alembic upgrade head`. Живость и версия по-прежнему не требуют подключения к БД.

### В контейнерах

Понадобятся Docker и Docker Compose. Из корня репозитория выполните:

```sh
docker compose up -d --build --wait
docker compose run --rm --no-deps api alembic upgrade head
docker compose ps
curl -fsS http://localhost:8080/health
```

В Windows PowerShell используйте `curl.exe` вместо `curl`. Ожидаемый ответ: `{"status":"ok"}`. API доступен только на loopback, порт БД не публикуется. Копировать `.env.example` для Compose не нужно. Остановка: `docker compose down`; именованный том сохраняется. `/health` проверяет процесс, а не применение миграций.

### Демонстрация PostgreSQL (ЛР 4А)

После запуска Compose и применения миграций загрузите демонстрационные данные:

```sh
docker compose exec -T db psql -U freight -d freight -v ON_ERROR_STOP=1 < seeds/01_assignment_demo.sql
```

Для Windows PowerShell:

```powershell
$OutputEncoding = [System.Text.Encoding]::UTF8
Get-Content -Raw -Encoding UTF8 seeds/01_assignment_demo.sql |
    docker compose exec -T db psql -U freight -d freight -v ON_ERROR_STOP=1
```

В [Swagger UI](http://127.0.0.1:8080/docs) откройте
`POST /v1/orders/{order_id}/assignments`.

1. Передайте заказ `60000000-0000-4000-8000-000000000001` и тело
   `{"driver_id":"30000000-0000-4000-8000-000000000001","vehicle_id":"40000000-0000-4000-8000-000000000001"}`.
   Ожидается `201`.
2. То же тело для заказа `60000000-0000-4000-8000-000000000002` даёт
   `409`: заняты ресурсы на пересекающемся интервале.
3. Выполните `docker compose down`, затем `docker compose up -d --wait` без
   удаления тома. Повтор первого запроса даёт `409`; строку можно проверить
   командой `docker compose exec db psql -U freight -c "TABLE assignments;"`.

Наполнение повторяемое и не сбрасывает предыдущие назначения; для повторной
демонстрации с чистыми данными поднимите отдельный проект Compose с `-p`. Это
стенд первичного назначения М09, без аутентификации и внешней маршрутизации.
Конкурентные запросы и циклы миграций проверяются командой
`uv run --locked pytest -m postgres` при запущенном Docker; для проверок без Docker
используйте `uv run --locked pytest -m "not postgres"`.

### Ручная демонстрация назначения (ЛР 3Б)

После `uv sync --locked` запустите из корня проекта `uv run --locked python -m scripts.demo_assignment`. Стенд слушает только `127.0.0.1:8081`, не требует PostgreSQL и не меняет обычный запуск сервиса.

1. В [Swagger UI стенда](http://127.0.0.1:8081/docs) откройте `POST /v1/orders/{order_id}/assignments` и нажмите **Try it out**.
2. Укажите `order_id = demo-1` и тело `{"driver_id":"driver-1","vehicle_id":"vehicle-1"}`. Нажмите **Execute**. Ожидается `201` с идентификатором рейса и назначенной парой.
3. С тем же телом повторите запрос для `order_id = demo-2`. Он пересекается с первым заказом по времени; ожидается `409` о занятости ресурса.

Остановите сервер через `Ctrl+C`. Перезапуск сбрасывает тестовые назначения.

### Тесты и проверки качества

```sh
uv run pytest
uv run pytest --cov=src/freight_platform --cov-report=term-missing --cov-fail-under=75
uv run ruff format --check .
uv run ruff check .
uv run mypy src/
```

### Конфигурация

Переменные окружения имеют приоритет над `.env`. Рабочий `.env` не коммитится; в репозитории хранится только демонстрационный образец.

| Переменная | По умолчанию | Назначение |
|---|---|---|
| `PORT` | `8080` | Порт API, целое число от 1 до 65535 |
| `LOG_LEVEL` | `info` | `debug`, `info`, `warning` или `error` |
| `ENVIRONMENT` | `development` | `development`, `test` или `production`; последние два пишут журнал в JSON |
| `APP_VERSION` | `0.0.0-dev` | Версия, возвращаемая в `/version` |
| `DATABASE_URL` | Нет | Обязательный адрес PostgreSQL, например `postgresql://freight:freight@localhost:5432/freight` для локальной разработки |

Без `DATABASE_URL`, с неверным значением настройки или с неизвестным ключом в `.env` сервис не запускается. Неизвестные переменные, установленные в самой оболочке, игнорируются.

## Как внести изменение

1. Создать отдельную ветку от `main`.
2. Внести изменения и создать коммит согласно [CONTRIBUTING.md](CONTRIBUTING.md).
3. Отправить ветку на GitHub и открыть Pull Request.
4. Дождаться успешного CI и одобрения второго участника.
5. Объединить изменения с `main` через Squash and merge.

Прямые изменения основной ветки не допускаются.

## Документация

| Документ | Содержание |
|---|---|
| [requirements.md](docs/requirements.md) | Требования, персоны, MVP и ограничения |
| [customer-journey-map.md](docs/customer-journey-map.md) | Карты пути пользователей |
| [user-story-map.md](docs/user-story-map.md) | Пользовательские истории и релизы |
| [roadmap.md](docs/roadmap.md) | Дорожная карта |
| [gantt.md](docs/gantt.md) | План разработки по неделям |
| [process.md](docs/process.md) | Команда, процессы, DoR и DoD |
| [CHANGELOG.md](docs/CHANGELOG.md) | История изменений |

## Лицензия

Проект распространяется по лицензии MIT. Полный текст — в [LICENSE](LICENSE).

## Документация ЛР 2

- [Требования и бизнес-показатели](docs/requirements.md)
- [Матрица прослеживаемости](docs/traceability.md)
- [Модель предметной области](docs/domain/event-storming.md)
- [Архитектурные решения](docs/adr/README.md)
- [Архитектурные диаграммы и API](docs/architecture/README.md)

Оплата через платёжный провайдер и денежные расчёты исключены из MVP; согласованная цена перевозки остаётся в заказе.
