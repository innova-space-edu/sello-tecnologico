#!/usr/bin/env bash
# Upgrade only the existing loopback pilot; do not modify systemd units, config, Funnel or storage.
set -euo pipefail
set +x
umask 077
[[ $EUID == 0 ]] || { echo 'Run with sudo'; exit 1; }
dest=/opt/crealab-disk-pilot
base=https://raw.githubusercontent.com/innova-space-edu/sello-tecnologico/85da96f3365b92fbce4d308cacdc0c7466693a6a/services/innova-storage-dell
[[ -d "$dest" && ! -L "$dest" && -f /etc/crealab-disk-pilot/config.json ]]
systemctl is-active --quiet crealab-disk-http-pilot.service
systemctl is-active --quiet crealab-disk-pilot.service
[[ ! -e "$dest/local_tickets.py" ]]
(cd "$dest"; sha256sum -c <<'HASH'
c71a32971cb1db66154942153d83deffa321989cfee54380393ddb1d90da490e  local_broker.py
27a1e229368b7498d4802ea2c2cbbced8668f2ec72694b161bd7fcc20b54c3c0  local_http.py
5a69b9106c7233ae1cff79d00f79c702b8cb7f5b6c971c2cfdd9bde65a2b4773  local_pilot_runtime.py
HASH
)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
for f in local_broker.py local_http.py local_pilot_runtime.py local_tickets.py; do
  curl -fsS --proto '=https' --max-time 30 "$base/$f" -o "$tmp/$f"
done
(cd "$tmp"; sha256sum -c <<'HASH'
3bfc9917a69bb5a6e03c9d66131de1f078d698d4954097513ff6841051e0cb1b  local_broker.py
4fcde49d781af88032b28f2a1190cde80a4e80bac40812ea733eb5f6e1441472  local_http.py
9f13159f150c293a0a688f5276dd80464d77424ffba8e72c5ad9c664bd1318af  local_pilot_runtime.py
ab8f93936e3097e91759896b2aa8ae7dd27f7924f8c6df2dc8b8be5d51de9e4b  local_tickets.py
HASH
)
python3 -m py_compile "$tmp/"*.py
backup=$(mktemp -d /var/backups/crealab-disk-pilot-ticket.XXXXXXXX)
cp -a "$dest/local_broker.py" "$dest/local_http.py" "$dest/local_pilot_runtime.py" "$backup/"
rollback(){
  echo 'FAIL: restaurando lector anterior'
  systemctl stop crealab-disk-http-pilot.service crealab-disk-pilot.service || true
  for f in local_broker.py local_http.py local_pilot_runtime.py; do install -m 0644 "$backup/$f" "$dest/$f"; done
  rm -f "$dest/local_tickets.py"
  systemctl start crealab-disk-pilot.service
  systemctl start crealab-disk-http-pilot.service
  echo "Respaldo: $backup"
}
trap 'rollback; rm -rf "$tmp"' EXIT
systemctl stop crealab-disk-http-pilot.service crealab-disk-pilot.service
for f in local_broker.py local_http.py local_pilot_runtime.py local_tickets.py; do install -m 0644 "$tmp/$f" "$dest/$f"; done
systemctl start crealab-disk-pilot.service
systemctl start crealab-disk-http-pilot.service
url=http://127.0.0.1:8793/v1/evidences/93a03b17-256b-491e-9883-cbd99f7d0d28
status=000
for i in $(seq 1 20); do
  status=$(curl -sS --max-time 3 -o /dev/null -w '%{http_code}' "$url/content" 2>/dev/null || true)
  [[ "$status" == 401 ]] && break
  sleep 1
done
[[ "$status" == 401 ]]
[[ "$(curl -sS --max-time 3 -X POST -o /dev/null -w '%{http_code}' "$url/ticket" 2>/dev/null || true)" == 401 ]]
[[ "$(curl -sS --max-time 3 -o /dev/null -w '%{http_code}' "$url/media/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa")" == 404 ]]
[[ "$(ss -H -lnt 'sport = :8793' | awk '{print $4}')" == 127.0.0.1:8793 ]]
systemctl is-active --quiet crealab-disk-pilot.service
systemctl is-active --quiet crealab-disk-http-pilot.service
trap 'rm -rf "$tmp"' EXIT
echo "PASS: gateway actualizado, ticket anónimo 401, ticket inexistente 404, loopback conservado."
echo "PASS: respaldo de versión anterior $backup; sin cambios a Funnel, almacenamiento ni producción."
