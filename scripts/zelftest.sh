#!/usr/bin/env bash
# De zelftests van de ophaalscripts, zonder netwerk en zonder iets in data/ te
# schrijven. Een script met --zelftest draait vanzelf mee; een script zonder
# krijgt alleen de controle dat het te lezen is.
#
#   bash scripts/zelftest.sh
#
# Vraagt Python 3.12 of nieuwer, zonder extra pakketten.
set -euo pipefail
cd "$(dirname "$0")/.."
export PYTHONDONTWRITEBYTECODE=1

fout=0
for script in scripts/*.py; do
  python3 -c 'import ast, sys; ast.parse(open(sys.argv[1], encoding="utf-8").read())' "$script" || fout=1
  grep -q -- '"--zelftest"' "$script" || continue
  if uitvoer=$(python3 "$script" --zelftest 2>&1); then
    echo "ok    $script"
  else
    echo "FOUT  $script"
    echo "$uitvoer"
    fout=1
  fi
done
exit "$fout"
