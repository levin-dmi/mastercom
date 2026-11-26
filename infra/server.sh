#!/usr/bin/env bash
# Выполняется на сервере из каталога установки.
set -euo pipefail
umask 077
die() { echo "$*" >&2; exit 1; }
exec 9>.deploy.lock
flock -n 9 || die 'Другая операция с Mastercom ещё выполняется.'
action=${1:?}
current=
[[ ! -f current ]] || read -r current < current
compose() {
    docker compose --env-file app.env --env-file "$release/release.env" -f "$release/compose.prod.yaml" "$@"
}
record() {
    printf '%s\n' "$2" > "$1.tmp"
    mv -f "$1.tmp" "$1"
}
applied_migrations() {
    local migration_table
    migration_table=$(compose exec -T db psql -U postgres -d mastercom -XAt -v ON_ERROR_STOP=1 \
        -c "SELECT to_regclass('public.django_migrations') IS NOT NULL") || return
    if [[ $migration_table == t ]]; then
        compose exec -T db psql -U postgres -d mastercom -XAt -F : -v ON_ERROR_STOP=1 \
            -c 'SELECT app, name FROM public.django_migrations ORDER BY app, name'
    fi
}
verify_backup() {
    compose exec -T db pg_restore --exit-on-error --file=/dev/null < "$1"
}
start_and_check() {
    compose up -d --no-deps --wait app
    compose up -d --no-deps web
    local host path status
    host=$(sed -n 's/^PUBLIC_HOST=//p' "$release/release.env")
    for path in /accounts/login/ /static/admin/css/base.css /static/favicon/favicon.ico; do
        status=$(curl -sS --max-time 10 --retry 5 --retry-all-errors --fail -o /dev/null -w '%{http_code}' "https://$host$path") || { compose stop web; return 1; }
        [[ $status == 200 ]] || { compose stop web; return 1; }
    done
}
case "$action" in
    news)
        [[ -n $current && ! -f pending ]] || die 'Рассылка приостановлена.'
        release=$current
        compose exec -T app sh -ec 'exec python manage.py send_news "${NEWS_RECIPIENT:?}"'
        exit
        ;;
    rollback)
        source_release=$current
        [[ ! -f pending ]] || read -r source_release < pending
        [[ -n $source_release && -s $source_release/compatible-previous ]] || die 'Нет подтверждённого совместимого релиза. Проверьте резервную копию и миграции.'
        release=$source_release
        [[ -f $release/migrations-before ]] || die 'Нет списка миграций до обновления.'
        applied=$(applied_migrations)
        [[ $applied == "$(cat "$release/migrations-before")" ]] || die 'Список миграций изменился. Автоматический откат остановлен.'
        read -r release < "$source_release/compatible-previous"
        compose run --rm --no-deps -T app python manage.py migrate --check
        record pending "$source_release"
        compose stop web app
        start_and_check
        record current "$release"
        rm -f pending
        exit
        ;;
    deploy) release=${2:?} ;;
    *) die 'Неизвестная операция.' ;;
esac

if [[ -f pending ]]; then
    read -r pending_release < pending
    cmp -s "$release/release.env" "$pending_release/release.env" || die 'Сначала завершите прерванное обновление или выполните rollback.'
    release=$pending_release
fi
compose config -q
compose pull app
# Стабильный путь монтирования нужен и после обновления комплекта файлов.
if [[ ! -e init-role.sh ]]; then install -m 755 "$release/init-role.sh" init-role.sh; fi
compose up -d --wait db
manage() { compose run --rm -T --no-deps app python manage.py "$@"; }
manage check --deploy --fail-level WARNING
if [[ ! -f pending ]]; then
    record pending "$release"
fi
compose stop web app
if [[ ! -f "$release/migrations-before" ]]; then
    [[ ! -f "$release/migration-started" ]] || die 'Нет списка миграций до начала прерванного обновления.'
    applied=$(applied_migrations)
    record "$release/migrations-before" "$applied"
fi
mkdir -p backups
if [[ -f "$release/backup" ]]; then
    read -r dump < "$release/backup"
    verify_backup "$dump"
else
    dump="backups/${release##*/}.dump"
    compose exec -T db pg_dump -U postgres -Fc mastercom > "$dump.partial"
    verify_backup "$dump.partial"
    mv "$dump.partial" "$dump"
    record "$release/backup" "$dump"
fi
# Решение принимается один раз, до любой попытки изменить схему.
if [[ ! -f "$release/migration-started" ]]; then
    if [[ -n $current ]]; then
        record "$release/previous" "$current"
        if manage migrate --check; then
            record "$release/compatible-previous" "$current"
        fi
    fi
    touch "$release/migration-started"
fi
manage migrate --noinput
if [[ -z $current ]]; then manage init_reference_data; fi
start_and_check
record current "$release"
rm -f pending
