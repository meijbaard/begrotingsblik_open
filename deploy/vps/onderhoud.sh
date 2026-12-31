#!/usr/bin/env bash
# Zet de melding "We werken de site bij" aan of uit. Werkt meteen, zonder herstart, en
# blijft staan als de container wordt vervangen.
#   sudo ./onderhoud.sh aan | uit | stand
set -euo pipefail
cd "$(dirname "$0")"
vlag=stand/onderhoud
case "${1:-stand}" in
  aan) mkdir -p stand; touch "$vlag"; chmod 755 stand; echo "Onderhoud staat aan." ;;
  uit) rm -f "$vlag"; echo "Onderhoud staat uit." ;;
  stand) if [ -e "$vlag" ]; then echo "Onderhoud staat aan."; else echo "Onderhoud staat uit."; fi ;;
  *) echo "Gebruik: $0 aan | uit | stand" >&2; exit 2 ;;
esac
