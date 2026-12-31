#!/usr/bin/env bash
# Vraagt het certificaat aan of verlengt het, en laat de webserver het inlezen.
# Zet deze in de crontab, één keer per dag; is er niets te doen, dan gebeurt er niets.
set -euo pipefail
cd "$(dirname "$0")"
umask 077
[ -s geheim/transip.key ] || { echo "geheim/transip.key ontbreekt (zie README.md)" >&2; exit 1; }
docker compose --profile certificaat run --rm certificaat
if [ -n "$(docker compose ps -q web)" ]; then
  docker compose exec -T web sh -c 'nginx -t -q && nginx -s reload'
fi
