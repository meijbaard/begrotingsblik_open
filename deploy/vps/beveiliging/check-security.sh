#!/usr/bin/env bash
# Kijkt of de beveiliging van deze server nog werkt, en meldt alleen wat niet klopt
# als probleem. Verandert niets.
#
#   sudo check-security.sh          het rapport
#   sudo check-security.sh --meld   ook een melding naar Uptime Kuma
#   sudo check-security.sh --uur    wat de timer elk uur doet: melden, en het rapport bewaren
#                                   voor bij het inloggen (/var/log/security-report.txt)
#
# Er is iets mis als de laatste regel met PROBLEEM begint; de exitcode is dan 1.
set -uo pipefail
PATH=/usr/local/sbin:/usr/sbin:/usr/bin:/sbin:/bin
export LC_ALL=C
INSTELLINGEN=${INSTELLINGEN:-/etc/begrotingsblik/beveiliging.env}
BEWAAR=${BEWAAR:-/var/lib/begrotingsblik}
[ "$(id -u)" -eq 0 ] || { echo "Start dit met sudo." >&2; exit 1; }

if [ "${1:-}" = --uur ]; then
  rapport=${RAPPORT:-/var/log/security-report.txt}; tmp=$(mktemp)
  KLEUR=1 "$0" --meld > "$tmp"; uit=$?
  # Er staan IP-adressen in: alleen leesbaar voor de groep die installeer.sh meegeeft.
  install -m 640 -g "${RAPPORT_GROEP:-root}" "$tmp" "$rapport.nieuw" && mv "$rapport.nieuw" "$rapport"
  tail -2 "$tmp"; rm -f "$tmp"; exit "$uit"
fi

if [ -t 1 ] || [ -n "${KLEUR:-}" ]; then R=$'\e[31m'; G=$'\e[32m'; Y=$'\e[33m'; B=$'\e[1m'; N=$'\e[0m'; else R=; G=; Y=; B=; N=; fi
MIS=()
kop() { printf '\n%s%s%s\n' "$B" "$1" "$N"; }
goed() { printf '  %sok%s    %s\n' "$G" "$N" "$1"; }
let_op() { printf '  %slet op%s %s\n' "$Y" "$N" "$1"; }
mis() { printf '  %sMIS%s   %s\n' "$R" "$N" "$1"; MIS+=("$1"); }
instelling() { sed -nE "s/^$1=\"?([^\"]*)\"?[[:space:]]*\$/\1/p" "$INSTELLINGEN" 2>/dev/null | tail -1; }
aantal() { ipset list -t "$1" 2>/dev/null | awk -F': ' '/Number of entries/{print $2}'; }

# Land van een adres, bijvoorbeeld "NL, Netherlands". Onthoudt wat al is opgezocht.
declare -A LAND
land() { # zet het antwoord in $L
  if [ -z "${LAND[$1]:-}" ]; then
    local p=geoiplookup; [[ "$1" == *:* ]] && p=geoiplookup6
    local uit; uit=$("$p" "$1" 2>/dev/null | sed -n '1s/^[^:]*: //p')
    [[ -n "$uit" && "$uit" != *"not found"* && "$uit" != *"resolve"* ]] || uit=Onbekend
    LAND[$1]=$uit
  fi
  L=${LAND[$1]}
}

echo "${B}--- [ BEVEILIGINGSRAPPORT: $(hostname) ] ---${N}"
echo "Gemaakt op: $(date '+%d-%m-%Y %H:%M')"

kop "[ FAIL2BAN ]"
BETRAPT=()   # "adres jail"
for jail in sshd begrotingsblik-scanner; do
  if s=$(fail2ban-client status "$jail" 2>/dev/null); then
    ips=$(sed -n 's/.*Banned IP list:[[:space:]]*//p' <<<"$s")
    for ip in $ips; do BETRAPT+=("$ip $jail"); done
    goed "$jail: $(wc -w <<<"$ips") nu geblokkeerd"
  else mis "Fail2Ban bewaakt $jail niet"; fi
done

kop "[ GEMELD BIJ ABUSEIPDB ]"
LOGMAP=${LOGMAP:-/var/log/begrotingsblik}
if [ "$(instelling ABUSEIPDB_MELDEN)" = ja ]; then
  gemeld=$(zcat -f "$LOGMAP"/gemeld.log* 2>/dev/null | sort)
  if [ -z "$gemeld" ]; then echo "  Nog niemand gemeld."; else
    echo "  Laatste 12 maanden:  $(wc -l <<<"$gemeld")"
    echo "  Laatste 7 dagen:     $(awk -v d="$(date -d '7 days ago' +%Y-%m-%d)" '$1>=d' <<<"$gemeld" | wc -l)"
    laatste=$(tail -1 <<<"$gemeld"); land "${laatste##* }"; echo "  Laatste melding:     ${laatste##* } [$L] op ${laatste% *}"
  fi
else echo "  Melden staat uit (ABUSEIPDB_MELDEN=ja in $INSTELLINGEN zet het aan)."; fi

kop "[ NU GEBLOKKEERD ]"
if [ "${#BETRAPT[@]}" -eq 0 ]; then echo "  Niemand."; else
  echo "  ${#BETRAPT[@]} adressen op deze server betrapt:"
  for r in "${BETRAPT[@]:0:50}"; do land "${r% *}"; printf '  • %-39s %s[%s]%s %s\n' "${r% *}" "$Y" "$L" "$N" "${r##* }"; done
  [ "${#BETRAPT[@]}" -le 50 ] || echo "  … en nog $(( ${#BETRAPT[@]} - 50 ))"
fi

# Alle blokkades uit het logboek, zonder de blokkades die Fail2Ban na een herstart terugzet.
bans=$(zcat -f "${F2BLOG:-/var/log/fail2ban.log}"* 2>/dev/null | sed -nE 's/.*\] Ban ([0-9a-fA-F:.]+).*/\1/p')
# Adressen van de lijst die sinds de laatste verversing echt langskwamen.
geklopt=$({ ipset list bb-lijst4; ipset list bb-lijst6; } 2>/dev/null | awk '$2=="packets" && $3>0 {print $3, $1}' | sort -rn)

kop "[ PER LAND ]"
if [ -z "$bans$geklopt" ]; then echo "  Nog niets te melden."; else
  printf '  %-32s %9s %9s\n' "" "betrapt" "van lijst"
  {
    while read -r ip; do [ -z "$ip" ] || { land "$ip"; echo "b|$L"; }; done < <(sort -u <<<"$bans")
    while read -r _ ip; do [ -z "$ip" ] || { land "$ip"; echo "l|$L"; }; done <<<"$geklopt"
  } | awk -F'|' '{t[$2]++; if($1=="b") b[$2]++; else l[$2]++} END{for(x in t) printf "%d|%s|%d|%d\n",t[x],x,b[x],l[x]}' \
    | sort -t'|' -k1,1nr -k2,2 | head -20 | while IFS='|' read -r _ naam b l; do printf '  %-32s %9s %9s\n' "${naam:0:32}" "$b" "$l"; done
  echo "  betrapt: verschillende adressen in het logboek van Fail2Ban (ongeveer een maand)"
  echo "  van lijst: adressen van AbuseIPDB die sinds de laatste verversing langskwamen"
fi

kop "[ TOP 5 AANVALLERS ]"
if [ -z "$bans" ]; then echo "  Nog geen blokkades in het logboek."; else
  while read -r n ip; do land "$ip"; echo "  ${n}x geblokkeerd - $ip - ${Y}[$L]${N}"; done < <(sort <<<"$bans" | uniq -c | sort -rn | head -5)
fi
if [ -n "$geklopt" ]; then
  echo "  Van de lijst, op aantal pogingen:"
  while read -r n ip; do land "$ip"; echo "  ${n}x tegengehouden - $ip - ${Y}[$L]${N}"; done < <(head -5 <<<"$geklopt")
fi

kop "[ FIREWALL, BLACKLIST EN SSH ]"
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

kop "[ SITE ]"
naam=$(docker ps --filter publish=443 --format '{{.Names}}' 2>/dev/null | head -1)
domein=
[ -z "$naam" ] || domein=$(docker inspect -f '{{range .Config.Env}}{{println .}}{{end}}' "$naam" | sed -n 's/^BASISDOMEIN=//p')
if [ -z "$domein" ]; then mis "de container van de site draait niet"; else
  code=$(curl -s -o /dev/null -m 10 -w '%{http_code}' --noproxy '*' --resolve "$domein:443:127.0.0.1" "https://$domein/")
  case "$code" in
    200) goed "https://$domein geeft antwoord" ;;
    503) mis "https://$domein staat in onderhoud; uitzetten met sudo ./onderhoud.sh uit" ;;
    *) mis "https://$domein geeft $code" ;;
  esac
  eind=$(openssl s_client -connect 127.0.0.1:443 -servername "$domein" </dev/null 2>/dev/null | openssl x509 -noout -enddate -dateopt iso_8601 2>/dev/null | cut -d= -f2)
  if [ -n "$eind" ]; then
    dagen=$(( ($(date -d "$eind" +%s) - $(date +%s)) / 86400 ))
    [ "$dagen" -ge 14 ] && goed "certificaat nog $dagen dagen geldig" || mis "certificaat nog maar $dagen dagen geldig, verlengen lukt niet"
  else mis "geen certificaat gevonden"; fi
fi

# Eigen controles, bijvoorbeeld voor andere sites op deze server: elk script dat mislukt is
# een probleem, met zijn laatste regel als uitleg.
eigen=
for c in "${CONTROLES:-/etc/begrotingsblik/controles.d}"/*; do
  [ -x "$c" ] || continue
  [ -n "$eigen" ] || { kop "[ EIGEN CONTROLES ]"; eigen=1; }
  if uit=$(timeout 120 "$c" 2>&1); then goed "${c##*/}: ${uit##*$'\n'}"; else mis "${c##*/}: ${uit##*$'\n'}"; fi
done

kop "[ SYSTEEM ]"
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
