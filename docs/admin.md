# Администрирование Mastercom

## Подготовка сервера

1. На Mac и на сервере выполните `docker login ghcr.io -u levin-dmi`. Используйте разные GitHub-токены (classic): `write:packages` на Mac и `read:packages` на сервере под пользователем деплоя.
2. На сервере создайте `/opt/stack/mastercom/app.env` по [шаблону](../infra/app.env.example) и установите права `600`. Заполните `DJANGO_SECRET_KEY`, `DB_PASSWORD` и `DB_BOOTSTRAP_PASSWORD` независимыми значениями. Для ключа Django используйте `openssl rand -hex 48`, для каждого пароля — отдельный запуск `openssl rand -hex 32`. Настройки SMTP и `NEWS_RECIPIENT` понадобятся при настройке рассылки.
3. Направьте A-запись `my.mastercom.su` на `201.51.29.132`. В действующий Caddyfile добавьте блок, проверьте конфигурацию и перезагрузите Caddy. Сервис `web` подключается к общей с Caddy внешней сети `proxy`.

```caddyfile
my.mastercom.su {
    reverse_proxy mastercom-web:8000
}
```

На Mac скопируйте шаблон в `infra/deploy.env` и задайте параметры сервера. [Шаблон параметров](../infra/deploy.env.example)

```dotenv
SSH_HOST=root@201.51.29.132
DEPLOY_DIR=/opt/stack/mastercom
IMAGE_REPO=ghcr.io/levin-dmi/mastercom
PLATFORM=linux/amd64
PUBLIC_HOST=my.mastercom.su
PROXY_NETWORK=proxy
```

## Выпуск и развёртывание

Запускайте команды на Mac из корня репозитория. Для выпуска нужны чистое рабочее дерево и локальный `.env`. Тег образа берётся из `[project].version` в `pyproject.toml`. Например, версия `0.1.0` даёт тег `v0.1.0`. Для следующего патч-релиза выполните `make bump`. Команда повышает патч-версию и обновляет `uv.lock`. Перед выпуском закоммитьте `pyproject.toml` и `uv.lock` вместе. [Локальная настройка](development.md)

```bash
make release  # Опубликовать образ
make deploy   # Опубликовать при необходимости и развернуть
```

`make release` выполняет проверки и pytest на отдельной PostgreSQL, публикует образ и выводит ссылку с digest. `make deploy` выполняет выпуск при необходимости и передаёт digest в скрипт развёртывания. При повторном запуске `make deploy` использует опубликованный образ, если он собран из текущего коммита.

Релиз по известному digest можно развернуть вручную.

```bash
./infra/deploy.sh 'ghcr.io/levin-dmi/mastercom@sha256:…'
```

Скрипт развёртывания скачивает образ, сохраняет копию PostgreSQL в `backups/`, применяет миграции и проверяет страницу входа, CSS админки и favicon по HTTPS. При чистой установке он также заполняет справочники. Вход под пользователем и контрольный отчёт проверяются отдельно при приёмке.

## Назначение собственной организации существующим договорам

Перед выпуском с миграцией `incoming.0012` выберите в справочнике партнёров компанию, от лица которой заключены старые договоры. Сверьте название и ИНН. Если записи ещё нет, создайте её до обновления. ID виден в адресе карточки партнёра. Проверьте, что выбранная компания подходит для всех существующих договоров.

Укажите этот ID в `LEGACY_CONTRACT_ORGANIZATION_ID` в серверном `/opt/stack/mastercom/app.env` (локально — в `.env`). Выбирайте ID отдельно для каждой базы. Сначала проверьте перенос на копии базы, затем выполните штатный деплой. Миграция пометит компанию собственной и привяжет к ней договоры с пустой ссылкой. При пустой таблице договоров параметр можно пропустить. При отсутствии корректного ID в базе с договорами миграция остановится до заполнения данных.

До открытия записи сверьте число договоров с числом до обновления и результат запроса:

```sql
SELECT own_organization_id, count(*) FROM incoming_contract GROUP BY own_organization_id;
```

При переносе всех старых договоров на одну компанию запрос должен вернуть её ID и исходное число договоров. Откройте договор, связанный акт и оплату и сверьте название компании. После проверки параметр переноса можно убрать из файла окружения.

## Перенос MySQL

Восстановите дамп в отдельном контейнере MySQL 5.7 без опубликованных портов. Для Apple Silicon используйте образ `mysql:5.7.44` с `--platform linux/amd64`. В примере контейнер называется `mastercom-mysql`, база — `mastercom_django`, а пароль root задан через `MYSQL_ROOT_PASSWORD`.

```bash
gzip -dc /путь/к/дампу.sql.gz | docker exec -i mastercom-mysql sh -ec \
  'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" exec mysql -uroot --default-character-set=utf8mb4 mastercom_django'
```

Поднимите отдельную пустую PostgreSQL 18 и укажите её параметры `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER` и `DB_PASSWORD` в файле `$HOME/mastercom-target.env` с правами `600`. Затем выполните из корня репозитория:

```bash
uv run --locked --env-file "$HOME/mastercom-target.env" python src/manage.py migrate --noinput
uv run --locked --env-file "$HOME/mastercom-target.env" python infra/migrate_mysql.py mastercom-mysql mastercom_django
```

Команда сохраняет записи, хеши паролей и связи, сопоставляет права и типы содержимого Django, сверяет данные и выставляет последовательности. Активные сессии остаются в исходной базе.

Перед боевым переносом остановите запись и старое задание рассылки, проверьте, что дамп охватывает последние изменения. До подключения приложения к новой базе сверяйте строки, права, последовательности и отчёты. После переключения проверьте вход по HTTPS и загрузку статики.

При переходе с Timeweb использован дамп MySQL 5.7 с миграцией `incoming.0008_partner`. PostgreSQL, обслуживавшая стенд до подключения импортированных данных, сохранена на сервере как `mastercom_before_cutover_20261126`. Её проверенный дамп хранится в `/opt/stack/mastercom/backups/before-cutover-release.ZIG5CUpr.dump`.

## Откат и восстановление

Для совместимого отката запустите с Mac `./infra/rollback.sh`. Скрипт сверит применённые миграции со списком до обновления. Сведения об активном или прерванном выпуске хранятся в `current` и `pending`. В каталоге выпуска находятся `previous` и `backup` с путями к предыдущему выпуску и дампу.

Если схема изменилась, восстановите дамп в отдельную базу и проверьте с ней предыдущий образ. После возобновления записи сначала определите, как сохранить данные, появившиеся после снимка.

Из каталога установки на изолированном стенде подставьте каталог предыдущего выпуска и путь к дампу. Имя `mastercom_recovered` должно быть свободно.

```bash
previous=releases/release.XXXXXXXX
backup=backups/release.YYYYYYYY.dump
dc() {
    docker compose --env-file app.env --env-file "$previous/release.env" \
      -f "$previous/compose.prod.yaml" "$@"
}
dc exec -T db createdb -U postgres --owner=mastercom_app mastercom_recovered
dc exec -T db pg_restore --exit-on-error --single-transaction --no-owner \
  --no-privileges --role=mastercom_app -U postgres -d mastercom_recovered < "$backup"
dc run --rm -T --no-deps -e DB_NAME=mastercom_recovered app python manage.py migrate --check
```

Для проверки через HTTPS на изолированном стенде задайте `services.app.environment.DB_NAME: mastercom_recovered` в дополнительном Compose-файле и запустите `app` и `web` предыдущего выпуска с этим файлом. Сверьте отчёты и доступ к приложению.

# Контроль ошибок
docker logs --since 10m --timestamps mastercom-prod-app-1
