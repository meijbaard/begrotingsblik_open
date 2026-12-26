#!/usr/bin/env bash
# Kijkt of de beveiliging van deze server nog werkt, en meldt alleen wat niet klopt
# als probleem. Verandert niets.
#
#   sudo begrotingsblik-controle          het rapport
#   sudo begrotingsblik-controle --meld   ook een melding naar Uptime Kuma (elk uur, via de timer)
#
# Er is iets mis als de laatste regel met PROBLEEM begint; de exitcode is dan 1.
set -uo pipefail
PATH=/usr/local/sbin:/usr/sbin:/usr/bin:/sbin:/bin
export LC_ALL=C
INSTELLINGEN=${INSTELLINGEN:-/etc/begrotingsblik/beveiliging.env}
BEWAAR=${BEWAAR:-/var/lib/begrotingsblik}
[ "$(id -u)" -eq 0 ] || { echo "Start dit met sudo." >&2; exit 1; }

if [ -t 1 ]; then R=$'\e[31m'; G=$'\e[32m'; Y=$'\e[33m'; B=$'\e[1m'; N=$'\e[0m'; else R=; G=; Y=; B=; N=; fi
MIS=()
kop() { printf '\n%s%s%s\n' "$B" "$1" "$N"; }
goed() { printf '  %sok%s    %s\n' "$G" "$N" "$1"; }
let_op() { printf '  %slet op%s %s\n' "$Y" "$N" "$1"; }
mis() { printf '  %sMIS%s   %s\n' "$R" "$N" "$1"; MIS+=("$1"); }
instelling() { sed -nE "s/^$1=\"?([^\"]*)\"?[[:space:]]*\$/\1/p" "$INSTELLINGEN" 2>/dev/null | tail -1; }
aantal() { ipset list -t "$1" 2>/dev/null | awk -F': ' '/Number of entries/{print $2}'; }

echo "Beveiligingsrapport van $(hostname), $(date '+%d-%m-%Y %H:%M')"

kop "Blokkade"
for v in 4 6; do
  ipt=iptables; [ "$v" = 6 ] && ipt=ip6tables
  regels=$("$ipt" -w -t raw -S PREROUTING 2>/dev/null)
  for set in bb-lijst bb-betrapt; do
    grep -q -- "--match-set $set$v src -j DROP" <<<"$regels" || mis "IPv$v: de regel voor $set$v ontbreekt"
  done
  n=$(aantal "bb-lijst$v")
  if [ "${n:-0}" -gt 0 ]; then goed "IPv$v: $n adressen op de lijst, $(aantal "bb-betrapt$v") zelf betrapt"
  elif [ -n "$(instelling ABUSEIPDB_API_KEY)" ]; then mis "IPv$v: de lijst van AbuseIPDB is leeg"
  else let_op "IPv$v: geen AbuseIPDB-sleutel ingevuld, alleen Fail2Ban"; fi
done
if [ -s "$BEWAAR/lijst4" ]; then
  uren=$(( ($(date +%s) - $(stat -c %Y "$BEWAAR/lijst4")) / 3600 ))
  if [ "$uren" -gt 50 ]; then mis "de lijst is $uren uur oud (journalctl -u begrotingsblik-lijst)"; else goed "lijst $uren uur geleden ververst"; fi
fi
systemctl is-active -q begrotingsblik-lijst.timer || mis "de nachtelijke verversing staat uit"

kop "Fail2Ban"
for jail in sshd begrotingsblik-scanner; do
  if s=$(fail2ban-client status "$jail" 2>/dev/null); then
    nu=$(awk -F: '/Currently banned/{gsub(/[ \t]/,"",$2);print $2}' <<<"$s")
    totaal=$(awk -F: '/Total banned/{gsub(/[ \t]/,"",$2);print $2}' <<<"$s")
    goed "$jail: $nu geblokkeerd, $totaal sinds de start"
    ips=$(sed -n 's/.*Banned IP list:[[:space:]]*//p' <<<"$s")
    [ -z "$ips" ] || tr ' ' '\n' <<<"$ips" | head -10 | sed 's/^/          /'
  else mis "Fail2Ban bewaakt $jail niet"; fi
done

kop "Toegang"
fw=$(ufw status verbose 2>/dev/null)
if grep -q '^Status: active' <<<"$fw" && grep -q 'deny (incoming)' <<<"$fw"; then
  open=$(awk '/ALLOW IN/{print $1}' <<<"$fw" | sort -u | tr '\n' ' ')
  vreemd=$(tr ' ' '\n' <<<"$open" | grep -vxE '(22|80|443)(/tcp)?|OpenSSH|' | tr '\n' ' ')
  if [ -z "${vreemd// }" ]; then goed "firewall aan, open: $open"; else let_op "firewall aan, maar ook open: $vreemd"; fi
else mis "de firewall (ufw) staat uit of laat alles door"; fi
# Docker gaat langs ufw heen, dus een gepubliceerde poort staat echt open.
extra=$(docker ps --format '{{.Names}} {{.Ports}}' 2>/dev/null | grep -oE '^[^ ]+|(0\.0\.0\.0|\[::\]):[0-9-]+->' \
  | awk '/->/{sub(/.*:/,"");sub(/->/,"");if($0!="80"&&$0!="443")print naam":"$0;next}{naam=$0}' | sort -u | tr '\n' ' ')
[ -z "$extra" ] && goed "Docker opent alleen 80 en 443" || mis "Docker zet meer poorten open: $extra"
ssh=$(sshd -T 2>/dev/null)
for r in "passwordauthentication no" "kbdinteractiveauthentication no" "permitrootlogin no"; do
  grep -qx "$r" <<<"$ssh" && goed "ssh: $r" || mis "ssh: '$r' staat niet aan"
done

kop "Site"
naam=$(docker ps --filter publish=443 --format '{{.Names}}' 2>/dev/null | head -1)
domein=
[ -z "$naam" ] || domein=$(docker inspect -f '{{range .Config.Env}}{{println .}}{{end}}' "$naam" | sed -n 's/^BASISDOMEIN=//p')
if [ -z "$domein" ]; then mis "de container van de site draait niet"; else
  code=$(curl -s -o /dev/null -m 10 -w '%{http_code}' --noproxy '*' --resolve "$domein:443:127.0.0.1" "https://$domein/")
  [ "$code" = 200 ] && goed "https://$domein geeft antwoord" || mis "https://$domein geeft $code"
  eind=$(openssl s_client -connect 127.0.0.1:443 -servername "$domein" </dev/null 2>/dev/null | openssl x509 -noout -enddate -dateopt iso_8601 2>/dev/null | cut -d= -f2)
  if [ -n "$eind" ]; then
    dagen=$(( ($(date -d "$eind" +%s) - $(date +%s)) / 86400 ))
    [ "$dagen" -ge 14 ] && goed "certificaat nog $dagen dagen geldig" || mis "certificaat nog maar $dagen dagen geldig, verlengen lukt niet"
  else mis "geen certificaat gevonden"; fi
fi

kop "Systeem"
systemctl is-enabled -q unattended-upgrades 2>/dev/null && goed "beveiligingsupdates gaan vanzelf" || mis "automatische updates staan uit"
open=$(apt-get -s -o Debug::NoLocking=true upgrade 2>/dev/null | grep '^Inst ')
beveiliging=$(grep -c -- '-security' <<<"$open"); alle=$(grep -c '^Inst' <<<"$open")
if [ "$beveiliging" -gt 0 ]; then let_op "$beveiliging beveiligingsupdates staan klaar (gaan vannacht vanzelf)"; fi
[ "$alle" -eq 0 ] && goed "geen updates open" || let_op "$alle updates open: sudo apt update && sudo apt upgrade"
if [ -e /var/run/reboot-required ]; then
  d=$(( ($(date +%s) - $(stat -c %Y /var/run/reboot-required)) / 86400 ))
  [ "$d" -ge 3 ] && mis "een herstart wacht al $d dagen" || let_op "een update wacht op een herstart"
fi
vol=$(df --output=pcent / | tail -1 | tr -dc 0-9)
[ "$vol" -lt 85 ] && goed "schijf $vol% vol" || mis "schijf $vol% vol"

echo
if [ "${#MIS[@]}" -eq 0 ]; then stand=up; tekst="Alles in orde"; else stand=down; tekst="PROBLEEM (${#MIS[@]}): $(printf '%s; ' "${MIS[@]}")"; fi
echo "$tekst"

if [ "${1:-}" = --meld ]; then
  url=$(instelling UPTIME_KUMA_PUSH_URL); url=${url%%\?*}
  if [ -n "$url" ]; then
    # Het adres bevat een sleutel: via stdin, zodat het niet in de proceslijst staat.
    printf 'url = "%s"\n' "$url" | curl -fsS -m 15 -o /dev/null -G -K - \
      --data-urlencode "status=$stand" --data-urlencode "msg=${tekst:0:200}" 2>/dev/null \
      && echo "Gemeld aan Uptime Kuma." || echo "Melden aan Uptime Kuma mislukt."
  fi
fi
[ "$stand" = up ]
