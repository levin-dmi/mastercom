# Администрирование Mastercom

## Подготовка стенда

1. На Mac и на сервере выполните `docker login ghcr.io -u levin-dmi`. Используйте разные GitHub-токены (classic): `write:packages` на Mac и `read:packages` на сервере под пользователем деплоя.
2. На сервере создайте `/opt/stack/mastercom/app.env` по [шаблону](../infra/app.env.example) и установите права `600`. Заполните `DJANGO_SECRET_KEY`, `DB_PASSWORD` и `DB_BOOTSTRAP_PASSWORD` независимыми значениями. Для ключа Django используйте `openssl rand -hex 48`, для каждого пароля — отдельный запуск `openssl rand -hex 32`. Настройки SMTP и `NEWS_RECIPIENT` понадобятся при настройке рассылки.
3. Направьте A-запись `my2.mastercom.su` на `201.51.29.132`. В действующий Caddyfile добавьте блок, проверьте конфигурацию и перезагрузите Caddy. Сервис `web` подключается к общей с Caddy внешней сети `proxy`.

```caddyfile
my2.mastercom.su {
    reverse_proxy mastercom-web:8000
}
```

На Mac скопируйте [шаблон](../infra/deploy.env.example) в `infra/deploy.env` и задайте параметры стенда.

```dotenv
SSH_HOST=root@201.51.29.132
DEPLOY_DIR=/opt/stack/mastercom
IMAGE_REPO=ghcr.io/levin-dmi/mastercom
PLATFORM=linux/amd64
PUBLIC_HOST=my2.mastercom.su
PROXY_NETWORK=proxy
```

## Выпуск и развёртывание

Запускайте команды на Mac из корня репозитория. Для выпуска нужны чистое рабочее дерево, локальный `.env` из [инструкции по разработке](development.md) и свободный тег.

```bash
./infra/release.sh v0.1.0-rc.1
```

Скрипт выполняет проверки и pytest на отдельной PostgreSQL, публикует образ и выводит ссылку с digest. Подставьте полную ссылку из последней строки вывода.

```bash
./infra/deploy.sh 'ghcr.io/levin-dmi/mastercom@sha256:…'
```

Эта команда используется для чистой установки и обновления. Скрипт скачивает образ, сохраняет копию PostgreSQL в `backups/`, применяет миграции и проверяет страницу входа, CSS админки и favicon по HTTPS. При чистой установке он также заполняет справочники.

Проверка рассылки отложена. Перенос MySQL и проверка восстановления описаны в [плане шага 6](../TODO.md#6-отрепетировать-обновление-и-восстановление). После приёмки переноса потребуется переключить DNS, Caddy и `PUBLIC_HOST` на `my.mastercom.su`.
