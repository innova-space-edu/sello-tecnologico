#!/usr/bin/env bash
# Only replace the installed read authorization module; no database/storage write.
set -Eeuo pipefail
umask 077
[[ $EUID == 0 ]]
ROOT=/opt/crealab-disk-pilot
AUTH="$ROOT/local_read_auth.py"
BROKER=crealab-disk-pilot.service
HTTP=crealab-disk-http-pilot.service
SOCKET=crealab-disk-pilot.socket
mountpoint -q /mnt/intranet-backup-disk
exec 9>/run/lock/crealab-quota-read-scope.lock
flock -x 9
[[ -d "$ROOT" && ! -L "$ROOT" && -f "$AUTH" && ! -L "$AUTH" ]]
[[ "$(stat -c '%u' "$ROOT")" == 0 && "$(stat -c '%u' "$AUTH")" == 0 ]]
echo "f6e561c1ff3b84797c015264e4797559fbf7b5cf1a3b34851c4d21a2f5be07e3  $ROOT/local_pilot_runtime.py" | sha256sum -c -
OLD=400d4d98e700334adc60f56ab4ae14d54f2e275d4543e203156ed00694902835
NEW=ad36a4d2f111d85990d62dcf59e4bddd27aa0591f7bb3dffb56c0f3d415f6a5e
WORK=$(mktemp -d /var/tmp/crealab-quota-auth.XXXXXX)
trap 'rm -rf "$WORK"' EXIT
curl -fsS --proto '=https' --max-time 60 'https://raw.githubusercontent.com/innova-space-edu/sello-tecnologico/784b8c4fd5efb0544b30d27ac3595d2bc986986f/services/innova-storage-dell/local_read_auth.py' -o "$WORK/local_read_auth.py"
echo "$NEW  $WORK/local_read_auth.py" | sha256sum -c -
python3 -I -B -c 'import pathlib,sys;p=pathlib.Path(sys.argv[1]);compile(p.read_bytes(),p.name,"exec")' "$WORK/local_read_auth.py"
state=$(systemctl show -p ActiveState --value "$BROKER")
[[ "$state" == active || "$state" == inactive ]]
health(){
  systemctl is-active --quiet "$SOCKET"
  systemctl is-active --quiet "$HTTP"
  local i status=000
  for i in $(seq 1 20); do
    status=$(curl -sS --max-time 4 -o /dev/null -w '%{http_code}' 'http://127.0.0.1:8793/v1/evidences/93a03b17-256b-491e-9883-cbd99f7d0d28/content' 2>/dev/null || true)
    [[ "$status" == 401 ]] && break
    sleep 1
  done
  [[ "$status" == 401 ]]
  [[ "$(ss -H -lnt 'sport = :8793' | awk '{print $4}')" == 127.0.0.1:8793 ]]
  for i in 93a03b17-256b-491e-9883-cbd99f7d0d28 6eaf54f1-25b7-4be9-a7ac-d3e9db241a1a; do
    [[ "$(curl -sS --max-time 5 -o /dev/null -w '%{http_code}' "http://127.0.0.1:8793/v1/evidences/$i/content")" == 401 ]]
    [[ "$(curl -sS --max-time 5 -X POST -o /dev/null -w '%{http_code}' "http://127.0.0.1:8793/v1/evidences/$i/ticket")" == 401 ]]
    [[ "$(curl -sS --max-time 5 -o /dev/null -w '%{http_code}' "http://127.0.0.1:8793/v1/evidences/$i/media/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa")" == 404 ]]
  done
}
health
current=$(sha256sum "$AUTH" | awk '{print $1}')
if [[ "$current" == "$NEW" ]]; then
  echo 'PASS: authorization module already installed; no changes'
  exit 0
fi
[[ "$current" == "$OLD" ]] || { echo "FAIL: installed authorization hash differs; no changes: $current"; exit 1; }
BACKUP=$(mktemp -d /var/backups/crealab-quota-auth.XXXXXX)
cp -a "$AUTH" "$BACKUP/"
echo "$OLD  $BACKUP/local_read_auth.py" | sha256sum -c -
echo "Backup: $BACKUP"
rollback(){
  rc=$?
  trap - EXIT
  if [[ "$rc" != 0 ]]; then
    echo "FAIL: restoring original authorization module"
    set +e
    systemctl stop "$HTTP" "$BROKER"
    cp -a "$BACKUP/local_read_auth.py" "$ROOT/.quota-auth-rollback"
    mv -fT "$ROOT/.quota-auth-rollback" "$AUTH"
    echo "$OLD  $AUTH" | sha256sum -c -
    if [[ "$state" == active ]]; then systemctl start "$BROKER"; fi
    systemctl start "$HTTP"
    health || echo "CRITICAL: inspect reader services; backup $BACKUP"
  fi
  rm -rf "$WORK"
  exit "$rc"
}
trap rollback EXIT
systemctl stop "$HTTP" "$BROKER"
echo "$OLD  $AUTH" | sha256sum -c -
install -o root -g root -m 0644 "$WORK/local_read_auth.py" "$ROOT/.quota-auth-new"
mv -fT "$ROOT/.quota-auth-new" "$AUTH"
echo "$NEW  $AUTH" | sha256sum -c -
systemctl start "$BROKER"
systemctl start "$HTTP"
systemctl is-active --quiet "$BROKER"
health
echo 'PASS: authorization module installed; original and quota reader anonymous checks; invalid ticket denied'
echo 'PASS: existing socket, loopback, installed 14-ID runtime and backups preserved'
echo 'PASS: no registry flags, no database/storage writes, no Funnel/unit changes'
