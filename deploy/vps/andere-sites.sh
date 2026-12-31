#!/bin/sh
# Draait in de webserver en neemt elk bestand /etc/nginx/andere-sites/*.conf op, één voor één.
# Bij het starten: klopt er een niet, dan start de webserver zonder die ene.
# Met `herlaad`: ook inlezen, maar niet als een site die al draaide daardoor zou wegvallen.
set -u
lijst=/etc/nginx/conf.d/zz-andere-sites.conf
oud=
[ "${1:-}" != herlaad ] || oud=$(cat "$lijst" 2>/dev/null)
weg=0
: > "$lijst"
for f in /etc/nginx/andere-sites/*.conf; do
  [ -e "$f" ] || continue
  goed=$(cat "$lijst")
  echo "include $f;" >> "$lijst"
  if fout=$(nginx -t 2>&1); then echo "andere-sites: $f staat aan"; continue; fi
  printf '%s\n' "$goed" > "$lijst"
  echo "andere-sites: $f OVERGESLAGEN: $(printf '%s\n' "$fout" | grep -m1 emerg | sed 's/.*\[emerg\] [0-9#]*: //;s/: BIO_new_file.*//')" >&2
  case "$oud" in *"include $f;"*) weg=1 ;; esac
done
[ "${1:-}" = herlaad ] || exit 0
if [ "$weg" = 1 ] || ! nginx -t -q; then
  printf '%s\n' "$oud" > "$lijst"
  echo "andere-sites: niet ingelezen, alles draait door zoals het was" >&2
  exit 1
fi
nginx -s reload 2>/dev/null
