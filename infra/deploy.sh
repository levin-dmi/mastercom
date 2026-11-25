#!/usr/bin/env bash
# Передаёт отдельный комплект файлов релиза и запускает его по SSH.
set -euo pipefail
cd "$(dirname "$0")"
source deploy.env
ref=${1:?Укажите репозиторий@sha256:digest}
[[ ${ref%@*} == "$IMAGE_REPO" && ${ref#*@} =~ ^sha256:[a-f0-9]{64}$ ]] || exit 2
[[ $DEPLOY_DIR =~ ^/[a-zA-Z0-9_./-]+$ && $PUBLIC_HOST =~ ^[a-zA-Z0-9.-]+$ && $PROXY_NETWORK =~ ^[a-zA-Z0-9_-]+$ ]]
bundle=$(ssh "$SSH_HOST" "umask 077 && cd '$DEPLOY_DIR' && test -s app.env && mkdir -p releases && mktemp -d releases/release.XXXXXXXX")
[[ $bundle =~ ^releases/release\.[a-zA-Z0-9]+$ ]]
scp compose.prod.yaml server.sh postgres/init-role.sh "$SSH_HOST:$DEPLOY_DIR/$bundle/"
printf 'APP_IMAGE=%s\nPUBLIC_HOST=%s\nPROXY_NETWORK=%s\n' "$ref" "$PUBLIC_HOST" "$PROXY_NETWORK" |
    ssh "$SSH_HOST" "cd '$DEPLOY_DIR' && cat > '$bundle/release.env' && bash '$bundle/server.sh' deploy '$bundle'"
