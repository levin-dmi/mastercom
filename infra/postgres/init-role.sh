#!/usr/bin/env bash
# Создаёт роль приложения при первом запуске нового тома.
set -euo pipefail

psql --username "$POSTGRES_USER" --dbname postgres --set ON_ERROR_STOP=1 \
  --set app_user="$APP_DB_USER" --set app_password="$APP_DB_PASSWORD" \
  --set app_createdb="$APP_DB_CREATEDB" <<'SQL'
CREATE ROLE :"app_user" LOGIN PASSWORD :'app_password';
\if :app_createdb
ALTER ROLE :"app_user" CREATEDB;
\endif
SQL

if [[ "$APP_DB_CREATE" == true ]]; then
  psql --username "$POSTGRES_USER" --dbname postgres --set ON_ERROR_STOP=1 \
    --set app_user="$APP_DB_USER" --set app_database="$APP_DB_NAME" <<'SQL'
CREATE DATABASE :"app_database" OWNER :"app_user";
SQL
fi
