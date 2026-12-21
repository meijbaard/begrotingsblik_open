#!/usr/bin/env bash
# Eén ingang voor alle toetsen: de rekenkernen (app/src/lib), de cijferbestanden
# en hun somcontroles, en of de site werkelijk zonder server-kant werkt.
#
#   bash scripts/test.sh
#
# Vraagt Node 22.18 of nieuwer (die leest TypeScript rechtstreeks) en de
# pakketten van de site (npm ci in app/). Faalt een somcontrole, dan tellen de
# cijfers niet meer op en hoort de wijziging niet in de hoofdtak.
set -euo pipefail
cd "$(dirname "$0")/.."

if [ ! -d app/node_modules ]; then
  echo "Installeer eerst de pakketten: (cd app && npm ci)" >&2
  exit 1
fi

# Elk toetsbestand draait vanzelf mee, ook een nieuw. cijferbestanden.test.mjs
# rekent de afgeleide cijfers na: een met de hand aangepaste uitkomst valt daar
# door de mand.
node --test app/src/lib/*.test.ts scripts/*.test.mjs
