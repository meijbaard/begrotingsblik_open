#!/bin/sh
# Laat de server van de bezoekteller toe in de Content-Security-Policy.
#   sh teller-in-csp.sh <headers.conf> <adres van het script, of leeg>
set -eu
[ -n "$2" ] || exit 0
host=$(printf '%s' "$2" | sed -nE 's#^(https://[a-z0-9.-]+)/.*#\1#p')
[ -n "$host" ] || { echo "STATISTIEK_SCRIPT is geen https-adres: $2" >&2; exit 1; }
sed -i "s#script-src 'self'#& $host#; s#connect-src 'self'#& $host#" "$1"
[ "$(grep -o "'self' $host" "$1" | wc -l)" -eq 2 ] || { echo "De CSP is niet aangepast" >&2; exit 1; }
