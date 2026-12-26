#!/usr/bin/env bash
# Blokkeert IP-adressen, vóór Docker en ufw:
#   - de lijst van AbuseIPDB met adressen die elders al aanvallen, elke dag ververst;
#   - de adressen die Fail2Ban op deze server betrapt.
#
#   blokkeer regels   zet de regels neer en de laatst bewaarde lijst terug (bij het opstarten)
#   blokkeer lijst    haalt de nieuwste lijst op
#   blokkeer status   laat zien wat er staat
#   blokkeer meld <ip> <categorieën>   meldt een adres bij AbuseIPDB (doet Fail2Ban)
#
# De regels staan in de tabel raw. Daar komt al het verkeer langs, ook dat voor
# Docker, dat ufw overslaat. `ufw reload` en een herstart van Docker raken ze niet.
set -euo pipefail
PATH=/usr/sbin:/usr/bin:/sbin:/bin
INSTELLINGEN=${INSTELLINGEN:-/etc/begrotingsblik/beveiliging.env}
BEWAAR=${BEWAAR:-/var/lib/begrotingsblik}
[ "$(id -u)" -eq 0 ] || { echo "Start dit met sudo." >&2; exit 1; }

# Alleen deze twee regels lezen; het bestand wordt niet als script uitgevoerd.
instelling() { sed -nE "s/^$1=\"?([^\"]*)\"?[[:space:]]*\$/\1/p" "$INSTELLINGEN" 2>/dev/null | tail -1; }

aantal() { ipset list -t "$1" 2>/dev/null | awk -F': ' '/Number of entries/{print $2}'; }

regel() { # <iptables|ip6tables> <plek> <set> <ACCEPT|DROP>
  "$1" -w -t raw -C PREROUTING -m set --match-set "$3" src -j "$4" 2>/dev/null \
    || "$1" -w -t raw -I PREROUTING "$2" -m set --match-set "$3" src -j "$4"
}

# Een set die al bestaat blijft zoals hij is: hij kan gevuld zijn.
maak() { ipset list -t "$1" >/dev/null 2>&1 || ipset create "$@"; }

regels() {
  local v fam ipt adres
  for v in 4 6; do
    [ "$v" = 4 ] && { fam=inet; ipt=iptables; } || { fam=inet6; ipt=ip6tables; }
    maak "bb-vertrouwd$v" hash:net family "$fam"
    maak "bb-lijst$v" hash:ip family "$fam" counters
    maak "bb-betrapt$v" hash:ip family "$fam" timeout 0
    # Leeg na een herstart, of nog zonder teller per adres: dan de bewaarde lijst terugzetten.
    if [ -s "$BEWAAR/lijst$v" ] && { [ "$(aantal "bb-lijst$v")" = 0 ] || ! ipset list -t "bb-lijst$v" | grep -q counters; }; then vul "$v" "$BEWAAR/lijst$v"; fi
    regel "$ipt" 1 "bb-vertrouwd$v" ACCEPT
    regel "$ipt" 2 "bb-lijst$v" DROP
    regel "$ipt" 2 "bb-betrapt$v" DROP
  done
  ipset flush bb-vertrouwd4; ipset flush bb-vertrouwd6
  for adres in $(instelling VERTROUWD); do
    case "$adres" in *:*) v=6 ;; *) v=4 ;; esac
    ipset add -exist "bb-vertrouwd$v" "$adres" || echo "VERTROUWD: $adres is geen adres" >&2
  done
}

# Vult eerst een tweede set en wisselt die dan om: er is geen moment zonder lijst.
# Gaat er iets mis, dan blijft de oude lijst staan.
vul() { # <4|6> <bestand>
  local fam=inet; [ "$1" = 6 ] && fam=inet6
  ipset destroy "bb-nieuw$1" 2>/dev/null || true
  ipset create "bb-nieuw$1" hash:ip family "$fam" counters \
    && sed "s/^/add bb-nieuw$1 /" "$2" | ipset restore -exist \
    && ipset swap "bb-nieuw$1" "bb-lijst$1" \
    && ipset destroy "bb-nieuw$1"
}

lijst() {
  local sleutel v patroon mis=0
  sleutel=$(instelling ABUSEIPDB_API_KEY)
  [ -n "$sleutel" ] || { echo "Geen ABUSEIPDB_API_KEY in $INSTELLINGEN; de lijst is overgeslagen."; return 0; }
  mkdir -p -m 700 "$BEWAAR"
  tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
  for v in 4 6; do
    patroon='^[0-9]{1,3}(\.[0-9]{1,3}){3}$'; [ "$v" = 6 ] && patroon='^[0-9a-fA-F:]*:[0-9a-fA-F:.]*$'
    # De sleutel gaat via stdin, zodat hij niet in de proceslijst staat.
    if printf 'header = "Key: %s"\n' "$sleutel" | curl -fsS --max-time 60 -K - -G -o "$tmp/ruw" \
        -H 'Accept: text/plain' -d limit=10000 -d confidenceMinimum=100 -d "ipVersion=$v" \
        "${ABUSEIPDB_ADRES:-https://api.abuseipdb.com/api/v2/blacklist}" \
      && { grep -E "$patroon" "$tmp/ruw" > "$tmp/lijst"; } && vul "$v" "$tmp/lijst"; then
      install -m 600 "$tmp/lijst" "$BEWAAR/lijst$v"
      echo "IPv$v: $(aantal "bb-lijst$v") adressen op de lijst."
    else
      echo "IPv$v: ophalen mislukt, de vorige lijst blijft staan ($(aantal "bb-lijst$v") adressen)." >&2
      mis=1
    fi
  done
  return "$mis"
}

meld() { # <ip> <categorieën>
  [ "$(instelling ABUSEIPDB_MELDEN)" = ja ] || return 0
  local sleutel; sleutel=$(instelling ABUSEIPDB_API_KEY)
  [ -n "$sleutel" ] && [[ "$1" =~ ^[0-9a-fA-F:.]+$ ]] && [[ "$2" =~ ^[0-9,]+$ ]] || return 0
  if printf 'header = "Key: %s"\n' "$sleutel" | curl -fsS --max-time 15 -K - -o /dev/null -H 'Accept: application/json' \
      --data-urlencode "ip=$1" --data-urlencode "categories=$2" --data-urlencode "comment=Fail2Ban" \
      "${ABUSEIPDB_MELDADRES:-https://api.abuseipdb.com/api/v2/report}"; then
    echo "$(date '+%Y-%m-%d %H:%M:%S') $1" >> "${GEMELD:-/var/log/begrotingsblik/gemeld.log}"
  fi
}

status() {
  local v
  for v in 4 6; do
    echo "IPv$v: $(aantal "bb-lijst$v") op de lijst, $(aantal "bb-betrapt$v") betrapt, $(aantal "bb-vertrouwd$v") vertrouwd"
  done
  echo "Tegengehouden pakketten:"
  { iptables -w -t raw -vnL PREROUTING; ip6tables -w -t raw -vnL PREROUTING; } | awk '/match-set bb-.*/ && $3=="DROP" {for(i=1;i<=NF;i++) if($i=="match-set") print "  " $(i+1) ": " $1}'
}

case "${1:-}" in
  regels) regels ;;
  lijst) regels; lijst ;;
  status) status ;;
  meld) meld "${2:-}" "${3:-}" ;;
  *) echo "Gebruik: $0 regels|lijst|status|meld" >&2; exit 2 ;;
esac
