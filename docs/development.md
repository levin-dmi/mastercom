# Локальная разработка

Django запускается на macOS через uv. Docker Compose поднимает PostgreSQL 18.7
для приложения на `127.0.0.1:55432` и отдельный экземпляр для pytest на
`127.0.0.1:55433`. У каждого экземпляра свой том. Из прикладных ролей создавать базы может
только тестовая.

Команды выполняются из корня проекта.

```bash
uv sync --locked
cp .env.example .env
```

В `.env` задайте свои значения для `DJANGO_SECRET_KEY`,
`DB_BOOTSTRAP_PASSWORD`, `DB_PASSWORD` и `TEST_DB_PASSWORD`. Пароли ролей
применяются при первом создании томов. Для существующего тома сначала
смените пароль роли в PostgreSQL, затем обновите `.env`. Файл `.env` читает
и Compose, и uv.
При локальном запуске письма выводятся в терминал.

```bash
docker compose --env-file .env -f infra/compose.dev.yaml up -d --wait
uv run --env-file .env python src/manage.py migrate --noinput
uv run --env-file .env python src/manage.py init_reference_data
uv run --env-file .env python src/manage.py createsuperuser
uv run --env-file .env python src/manage.py runserver
```

Команда `init_reference_data` добавляет отсутствующие статусы, способы
зачёта аванса и группы «Доходы» и «Подрядчики». Её можно запускать повторно.

Администрирование доступно на [локальном сервере](http://127.0.0.1:8000/admin/).
Добавьте пользователю нужную группу в админке. Для раздела клиентских договоров
и оплат нужна группа «Доходы». Вход в приложение доступен по
[форме входа](http://127.0.0.1:8000/accounts/login/).

## Проверки

```bash
uv run ruff check --fix .
uv run ruff format .
uv run basedpyright
uv run --env-file .env pytest
```

Pytest создаёт базу `test_mastercom` в сервисе `db-test`. Для повторного
использования добавьте `--reuse-db`. Для пересоздания базы при таком запуске
добавьте `--create-db`.

Контрольные данные для клиентского и подрядного договоров, ожидаемые суммы в
карточках и сводках и матрица доступа групп зафиксированы в тестах. Там же
проверяются вход, выход с CSRF, журнал при удалении, возврат из форм в обоих
разделах, вывод собственной организации в аналитике и создание договора из
карточки проекта. [Проверки пользовательских сценариев](../tests/incoming/test_views.py)
