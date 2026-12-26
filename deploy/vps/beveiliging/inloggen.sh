# Toont bij het inloggen het laatste beveiligingsrapport (elk uur gemaakt).
# Alleen in een venster, dus scp, rsync en losse ssh-opdrachten merken er niets van.
case "$-" in
  *i*)
    if [ -t 1 ] && [ -e /var/log/security-report.txt ] && [ ! -r /var/log/security-report.txt ]; then
      echo "Het beveiligingsrapport is voor jou niet leesbaar; bekijk het met: sudo check-security.sh"
    elif [ -t 1 ] && [ -r /var/log/security-report.txt ]; then
      cat /var/log/security-report.txt
      [ -z "$(find /var/log/security-report.txt -mmin +130 2>/dev/null)" ] \
        || printf '\nLET OP: dit rapport is ouder dan 2 uur; de controle draait niet meer.\n'
    fi ;;
esac
