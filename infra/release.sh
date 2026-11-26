#!/usr/bin/env bash
# Публикует образ для платформы сервера и при необходимости развёртывает его.
set -euo pipefail
cd "$(dirname "$0")/.."
action=${1:-}
if [[ $# -gt 1 || ( -n $action && $action != --deploy ) ]]; then
    echo 'Использование: infra/release.sh [--deploy]' >&2
    exit 2
fi
status=$(git status --porcelain)
[[ -z $status ]] || { echo 'Сначала зафиксируйте изменения.' >&2; exit 1; }
source infra/deploy.env
revision=$(git rev-parse --verify HEAD)
uv sync --locked
version=$(uv run --locked python -c 'import tomllib; print(tomllib.loads(open("pyproject.toml").read())["project"]["version"])')
if [[ ! $version =~ ^[A-Za-z0-9][A-Za-z0-9_.-]{0,126}$ ]]; then
    echo 'Версия в pyproject.toml недопустима для тега образа.' >&2
    exit 2
fi
tag="$IMAGE_REPO:v$version"
if published=$(docker buildx imagetools inspect "$tag" \
    --format '{{.Manifest.Digest}} {{index .Manifest.Annotations "org.opencontainers.image.revision"}}' 2>&1); then
    read -r digest published_revision <<< "$published"
    if [[ $action != --deploy || $published_revision != "$revision" ]]; then
        echo "Тег $tag уже опубликован. Для нового выпуска измените версию в pyproject.toml." >&2
        exit 1
    fi
    echo "Используем опубликованный образ $tag." >&2
else
    # Публиковать допустимо, только если реестр подтвердил отсутствие тега.
    case "$published" in
        *"$tag: not found"|*"manifest unknown"*) ;;
        *) printf '%s\n' "$published" >&2; exit 1 ;;
    esac
    uv run --locked ruff check .
    uv run --locked ruff format --check .
    uv run --locked basedpyright
    docker compose --env-file .env -f infra/compose.dev.yaml up -d --wait db-test
    uv run --locked --env-file .env pytest
    metadata=$(mktemp)
    trap 'rm -f "$metadata"' EXIT
    git archive "$revision" | docker buildx build --platform "$PLATFORM" -f infra/Dockerfile \
        --provenance=mode=min --annotation "index:org.opencontainers.image.revision=$revision" \
        -t "$tag" --metadata-file "$metadata" --push -
    digest=$(uv run --locked python -c 'import json,sys; print(json.load(open(sys.argv[1]))["containerimage.digest"])' "$metadata")
fi
if [[ ! $digest =~ ^sha256:[a-f0-9]{64}$ ]]; then
    echo "Не удалось получить digest образа $tag." >&2
    exit 1
fi
ref="$IMAGE_REPO@$digest"
printf '%s\n' "$ref"
if [[ $action == --deploy ]]; then
    infra/deploy.sh "$ref"
fi
