#!/usr/bin/env bash
# Zet de IP-blokkade op deze server. Nog een keer draaien kan altijd; doe dat ook
# na een wijziging in /etc/begrotingsblik/beveiliging.env of in deze map.
#   sudo ./installeer.sh
set -euo pipefail
cd "$(dirname "$0")"
[ "$(id -u)" -eq 0 ] || { echo "Start dit met sudo." >&2; exit 1; }
INST=/etc/begrotingsblik/beveiliging.env

apt-get install -y -q ipset iptables fail2ban logrotate curl geoip-bin geoip-database

install -d -m 700 /etc/begrotingsblik
if [ ! -e "$INST" ]; then
  install -m 600 /dev/null "$INST"
  cat > "$INST" <<'I'
# Sleutel van abuseipdb.com; leeg is zonder die lijst, alleen Fail2Ban.
ABUSEIPDB_API_KEY=
# Adressen die nooit geblokkeerd worden, met een spatie ertussen (je adres thuis).
VERTROUWD=
I
fi
grep -q '^ABUSEIPDB_MELDEN=' "$INST" || cat >> "$INST" <<'I'
# ja: wie hier betrapt wordt ook melden bij AbuseIPDB, zodat anderen hem kunnen weren.
ABUSEIPDB_MELDEN=
I
grep -q '^UPTIME_KUMA_PUSH_URL=' "$INST" || cat >> "$INST" <<'I'
# Adres van een push-monitor in Uptime Kuma; krijgt elk uur de uitkomst van de controle.
UPTIME_KUMA_PUSH_URL=
I
vertrouwd=$(sed -nE 's/^VERTROUWD="?([0-9a-fA-F:.\/ ]*)"?[[:space:]]*$/\1/p' "$INST" | tail -1)

install -m 755 blokkeer.sh /usr/local/sbin/begrotingsblik-blokkeer
install -m 755 check-security.sh /usr/local/sbin/check-security.sh
ln -sf check-security.sh /usr/local/sbin/check-security
rm -f /usr/local/sbin/begrotingsblik-controle  # de naam tot december 2026
install -m 644 melden.conf /etc/fail2ban/action.d/begrotingsblik-melden.conf
install -m 644 inloggen.sh /etc/profile.d/zz-security-report.sh
install -m 644 actie.conf /etc/fail2ban/action.d/begrotingsblik.conf
install -m 644 filter.conf /etc/fail2ban/filter.d/begrotingsblik-scanner.conf
sed "s#@VERTROUWD@#$vertrouwd#" jail.conf > /etc/fail2ban/jail.d/zz-begrotingsblik.local

# Zonder logbestand start Fail2Ban niet.
install -d -m 750 /var/log/begrotingsblik
[ -e /var/log/begrotingsblik/scanners.log ] || install -m 640 /dev/null /var/log/begrotingsblik/scanners.log
cat > /etc/logrotate.d/begrotingsblik <<'L'
/var/log/begrotingsblik/scanners.log {
    daily
    rotate 7
    maxsize 10M
    compress
    missingok
    notifempty
    copytruncate
}
/var/log/begrotingsblik/gemeld.log {
    monthly
    rotate 12
    missingok
    notifempty
}
L

cat > /etc/systemd/system/begrotingsblik-blokkeer.service <<'U'
[Unit]
Description=IP-blokkade: regels en bewaarde lijst terugzetten
Before=docker.service fail2ban.service
[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/local/sbin/begrotingsblik-blokkeer regels
[Install]
WantedBy=multi-user.target
U
cat > /etc/systemd/system/begrotingsblik-lijst.service <<'U'
[Unit]
Description=IP-blokkade: de lijst van AbuseIPDB verversen
Wants=network-online.target
After=network-online.target
[Service]
Type=oneshot
ExecStart=/usr/local/sbin/begrotingsblik-blokkeer lijst
U
cat > /etc/systemd/system/begrotingsblik-lijst.timer <<'U'
[Unit]
Description=IP-blokkade: elke nacht een nieuwe lijst
[Timer]
OnCalendar=*-*-* 03:40
RandomizedDelaySec=20m
Persistent=true
[Install]
WantedBy=timers.target
U
# Wie dit installeert, ziet het rapport bij het inloggen. Niet de groep sudo: daar zit
# een beheerder niet altijd in.
groep=$(id -gn "${SUDO_USER:-root}")
cat > /etc/systemd/system/begrotingsblik-controle.service <<U
[Unit]
Description=Controle van de beveiliging
After=docker.service fail2ban.service begrotingsblik-blokkeer.service
[Service]
Type=oneshot
Environment=RAPPORT_GROEP=$groep
ExecStart=/usr/local/sbin/check-security.sh --uur
U
cat > /etc/systemd/system/begrotingsblik-controle.timer <<'U'
[Unit]
Description=Controle van de beveiliging, elk uur
[Timer]
OnBootSec=5min
OnCalendar=hourly
RandomizedDelaySec=2min
[Install]
WantedBy=timers.target
U
systemctl daemon-reload
systemctl enable -q begrotingsblik-blokkeer.service begrotingsblik-lijst.timer begrotingsblik-controle.timer fail2ban
systemctl restart begrotingsblik-blokkeer.service
fail2ban-client -t
systemctl restart fail2ban
systemctl start begrotingsblik-lijst.timer begrotingsblik-controle.timer
# AbuseIPDB staat maar een paar verzoeken per dag toe: alleen ophalen als er nog niets is.
[ -s /var/lib/begrotingsblik/lijst4 ] || systemctl start begrotingsblik-lijst.service || echo "De lijst ophalen lukte niet: journalctl -u begrotingsblik-lijst" >&2
sleep 3
systemctl start begrotingsblik-controle.service || true
cat /var/log/security-report.txt
