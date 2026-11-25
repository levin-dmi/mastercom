#!/usr/bin/env bash
# Проверяет дерево релиза и публикует образ для платформы сервера.
set -euo pipefail
cd "$(dirname "$0")/.."
source infra/deploy.env
tag=${1:?Укажите версию}
[[ $tag =~ ^[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}$ && $tag != latest ]]
[[ -z $(git status --porcelain) ]] || { echo 'Сначала зафиксируйте изменения.' >&2; exit 1; }
uv sync --locked
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked basedpyright
docker compose --env-file .env -f infra/compose.dev.yaml up -d --wait db-test
uv run --locked --env-file .env pytest
metadata=$(mktemp)
trap 'rm -f "$metadata"' EXIT
if docker buildx imagetools inspect "$IMAGE_REPO:$tag" >/dev/null 2>&1; then
    echo 'Тег уже опубликован.' >&2
    exit 1
fi
git archive HEAD | docker buildx build --platform "$PLATFORM" -f infra/Dockerfile \
    -t "$IMAGE_REPO:$tag" --metadata-file "$metadata" --push -
digest=$(uv run --locked python -c 'import json,sys; print(json.load(open(sys.argv[1]))["containerimage.digest"])' "$metadata")
echo "$IMAGE_REPO@$digest"
