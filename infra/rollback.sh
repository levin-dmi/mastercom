#!/usr/bin/env bash
# Запускает возврат к сохранённому релизу под общей блокировкой на сервере.
set -euo pipefail
cd "$(dirname "$0")"
source deploy.env
[[ $DEPLOY_DIR =~ ^/[a-zA-Z0-9_./-]+$ ]]
ssh "$SSH_HOST" "cd '$DEPLOY_DIR' && bash -s rollback" < server.sh
