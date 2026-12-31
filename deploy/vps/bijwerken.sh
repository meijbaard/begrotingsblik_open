#!/usr/bin/env bash
# Haalt de nieuwste versie op en zet haar live. Het bouwen gebeurt terwijl de site
# draait; alleen rond de wissel staat de onderhoudsmelding aan. Gaat de wissel mis, dan
# blijft de melding staan. Stond ze al aan, dan blijft ze ook aan.
set -euo pipefail
# Zonder rechten op Docker: opnieuw, met sudo.
[ -w /var/run/docker.sock ] || [ "$(id -u)" = 0 ] || exec sudo "$0"

# Antwoordt de site op dit adres met deze code? Probeert het een halve minuut.
geeft() {
  local code=
  for _ in $(seq 15); do
    code=$(curl -s -o /dev/null -m 5 -w '%{http_code}' --noproxy '*' --resolve "$domein:443:127.0.0.1" "https://$domein$2" || true)
    [ "$code" != "$1" ] || return 0
    sleep 2
  done
  echo "https://$domein$2 geeft $code in plaats van $1. Kijk in: sudo docker compose logs web" >&2
  return 1
}

# Git draait als de gewone gebruiker, ook met sudo: anders komen er bestanden van root.
git() { if [ -n "${SUDO_USER:-}" ]; then sudo -H -u "$SUDO_USER" git "$@"; else command git "$@"; fi; }

# In een functie: git pull kan dit bestand veranderen terwijl het draait.
main() {
  cd "$(dirname "$0")"
  domein=$(sed -n 's/^BASISDOMEIN=//p' .env | tail -1)
  [ -n "$domein" ] || { echo "BASISDOMEIN ontbreekt in .env" >&2; exit 1; }
  stond=uit; [ ! -e stand/onderhoud ] || stond=aan
  git pull --ff-only
  docker compose build web
  ./onderhoud.sh aan
  trap 'echo "Mislukt. De onderhoudsmelding staat nog aan; uitzetten: sudo ./onderhoud.sh uit" >&2' ERR
  docker compose up -d web
  # De gegevens vallen buiten de melding: zo is de nieuwe versie te toetsen voor ze opengaat.
  geeft 200 /data/landelijk/gemeenten.json
  geeft 503 /
  if [ "$stond" = aan ]; then echo "Bijgewerkt. De melding stond al aan en blijft aan."; return; fi
  ./onderhoud.sh uit
  geeft 200 / || { ./onderhoud.sh aan; false; }
  echo "Bijgewerkt: $(git log -1 --format='%h %s')"
}
main "$@"; exit
