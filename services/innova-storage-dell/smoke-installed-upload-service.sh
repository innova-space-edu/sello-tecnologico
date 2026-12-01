#!/usr/bin/env bash
# Real-host integration smoke only. No cloud keys, no external publication,
# no Docker socket in the services, no production storage or service changes.
set -euo pipefail
set +x
umask 077
[[ $EUID == 0 ]] || { echo "Ejecuta con sudo"; exit 1; }
mountpoint -q /mnt/intranet-backup-disk
for n in crealab-upload-smoke.socket crealab-upload-smoke.service crealab-upload-http-smoke.service; do
  [[ ! -e "/run/systemd/system/$n" && ! -e "/etc/systemd/system/$n" ]] || { echo "FAIL: unidad existente; no se modifica"; exit 1; }
done
if ss -H -lnt 'sport = :8794' | grep -q .; then echo "FAIL: puerto 8794 ocupado"; exit 1; fi
base=https://raw.githubusercontent.com/innova-space-edu/sello-tecnologico/ebb1e07431ad4ccf6e61120a1dff6cda12fc6cf0/services/innova-storage-dell
run=$(mktemp -d /run/crealab-upload-smoke.XXXXXX)
scratch=""
units=0
created_user=0
cleanup() {
  rc=$?
  if ((units)); then
    if ((rc)); then
      journalctl -u crealab-upload-smoke.service -u crealab-upload-http-smoke.service -n 16 --no-pager || true
    fi
    systemctl stop crealab-upload-http-smoke.service crealab-upload-smoke.service crealab-upload-smoke.socket >/dev/null 2>&1 || true
    # Do not remove temporary data while either service could still be running.
    for n in crealab-upload-http-smoke.service crealab-upload-smoke.service crealab-upload-smoke.socket; do
      if systemctl is-active --quiet "$n"; then echo "FAIL: unidad activa; temporales conservados"; return 1; fi
    done
    rm -f /run/systemd/system/crealab-upload-smoke.socket /run/systemd/system/crealab-upload-smoke.service /run/systemd/system/crealab-upload-http-smoke.service
    systemctl daemon-reload || true
  fi
  if [[ -d "$run/private/gnupg" ]]; then
    gpgconf --homedir "$run/private/gnupg" --kill gpg-agent >/dev/null 2>&1 || true
  fi
  if [[ "$scratch" == /mnt/intranet-backup-disk/.crealab-upload-smoke-* && -d "$scratch" ]] && mountpoint -q /mnt/intranet-backup-disk; then rm -rf -- "$scratch"; fi
  if [[ "$run" == /run/crealab-upload-smoke.* ]]; then rm -rf -- "$run"; fi
  if ((created_user)); then userdel crealab-upload-http || true; fi
  if ((rc==0)); then echo "PASS: servicios temporales detenidos; producción, Funnel y respaldos intactos"; fi
}
trap cleanup EXIT
chmod 755 "$run"
install -d -m 755 "$run/code"
install -d -m 700 "$run/private" "$run/private/gnupg"
cd "$run/code"
for f in local_catalog.py local_read_auth.py local_http.py local_broker.py local_durable_store.py local_write_adapters.py local_upload_grant.py local_upload_receipt.py local_upload_http.py local_upload_broker.py local_clamd_stream.py local_upload_smoke_runtime.py; do
  curl -fsS --proto '=https' --max-time 30 "$base/$f" -o "$f"
done
sha256sum -c <<'HASHES'
84003d97f09d4f6897cefb90b96d66643b0e1abb6a12599518b483256b3da8e6  local_catalog.py
400d4d98e700334adc60f56ab4ae14d54f2e275d4543e203156ed00694902835  local_read_auth.py
4fcde49d781af88032b28f2a1190cde80a4e80bac40812ea733eb5f6e1441472  local_http.py
3bfc9917a69bb5a6e03c9d66131de1f078d698d4954097513ff6841051e0cb1b  local_broker.py
012f8173bd7b28e55f0ca94d001065e6d2f22867cb76f0b826b3be5db969368e  local_durable_store.py
09c76116f9f16dedbb0970a67f0ddcd9a0d5e743b3a052b227964fb1273fb88e  local_write_adapters.py
320e609aa387a45b77a1b5f63e2134dbd83df5c769283000df474ca24c5e22b4  local_upload_grant.py
6e664c3ec935b9b8d90a41a3ccc6c82d921fd4ef5e898bc90f72ad29a376756b  local_upload_receipt.py
9968def8eb276f87bd5b0a3c525db0e076dcfcfb30fe99a94ca35fe2d86b56ac  local_upload_http.py
d69a3fe25112789f77b7556fdc6dad15b4fa5bb51b6b31ace6713242abc7819e  local_upload_broker.py
e57d36d16ca4c589c955a6081126114550b73cb6e8a89bbf500571f3b5590e6e  local_clamd_stream.py
d875809b338a1055742ccd4f4a620c1c48505b9b71dd95b243fba276a728c802  local_upload_smoke_runtime.py
HASHES
chmod 644 ./*.py
# Discover existing scanner's private IPv4 without altering Docker/network.
ips=$(docker inspect --format '{{range .NetworkSettings.Networks}}{{println .IPAddress}}{{end}}' intranet-antivirus)
scanner=$(python3 -I - "$run/code" "$ips" <<'PY'
import sys
sys.path.insert(0,sys.argv[1])
from local_clamd_stream import ClamdScanner
for ip in sorted(set(sys.argv[2].split())):
    try:
        if ClamdScanner(ip).ping():
            print(ip);break
    except Exception:pass
else:raise SystemExit('FAIL: ClamAV no accesible mediante TCP privado 3310; no se cambió el contenedor')
PY
)
echo "PASS: ClamAV existente accesible por red privada"
# Temporary separate system account. Do not overwrite pre-existing identities.
if getent passwd crealab-upload-http >/dev/null || getent group crealab-upload-http >/dev/null; then
  echo "FAIL: identidad reservada existente; no se modifica"; exit 1
fi
useradd --system --user-group --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin crealab-upload-http
created_user=1
scratch=$(mktemp -d /mnt/intranet-backup-disk/.crealab-upload-smoke-XXXXXX)
mkdir "$scratch/CREALAB_STORAGE" "$scratch/CREALAB_BACKUP"
python3 - "$run" "$scratch" "$scanner" <<'PY'
import json,secrets,sys
from pathlib import Path
root=Path(sys.argv[1])/'private'
(root/'config.json').write_text(json.dumps(dict(grant_key=secrets.token_hex(32),receipt_key=secrets.token_hex(32),scratch=sys.argv[2],scanner_ip=sys.argv[3])))
(root/'gpg.pass').write_text(secrets.token_hex(32)+'\n')
PY
chmod 600 "$run/private/config.json" "$run/private/gpg.pass"
cat > "$run/code/launch.py" <<'PY'
import sys,runpy
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent))
runpy.run_module('local_upload_smoke_runtime',run_name='__main__')
PY
chmod 644 "$run/code/launch.py"
units=1
cat > /run/systemd/system/crealab-upload-smoke.socket <<UNIT
[Unit]
Description=Temporary CreaLab upload smoke socket
[Socket]
ListenStream=$run/broker.sock
SocketUser=root
SocketGroup=crealab-upload-http
SocketMode=0660
RemoveOnStop=yes
Backlog=2
UNIT
cat > /run/systemd/system/crealab-upload-smoke.service <<UNIT
[Unit]
Description=Temporary CreaLab upload broker
Requires=crealab-upload-smoke.socket
After=crealab-upload-smoke.socket
RequiresMountsFor=/mnt/intranet-backup-disk
[Service]
Type=simple
User=root
Group=root
ExecStartPre=/usr/bin/test ! -r /run/docker.sock
ExecStart=/usr/bin/python3 -I $run/code/launch.py broker $run
WorkingDirectory=$run/code
UMask=0077
NoNewPrivileges=yes
PrivateTmp=yes
PrivateDevices=yes
ProtectSystem=strict
ProtectHome=yes
ProtectKernelTunables=yes
ProtectKernelModules=yes
ProtectControlGroups=yes
RestrictNamespaces=yes
RestrictSUIDSGID=yes
RestrictAddressFamilies=AF_UNIX AF_INET
CapabilityBoundingSet=
IPAddressDeny=any
IPAddressAllow=$scanner/32
ReadWritePaths=$scratch $run/private
InaccessiblePaths=-/run/docker.sock -/etc/crealab-backup -/var/lib/crealab-backup -/mnt/intranet-backup-disk/CREALAB_STORAGE -/mnt/intranet-backup-disk/CREALAB_BACKUP
MemoryMax=192M
MemorySwapMax=0
TasksMax=24
CPUQuota=75%
Restart=no
UNIT
cat > /run/systemd/system/crealab-upload-http-smoke.service <<UNIT
[Unit]
Description=Temporary CreaLab unprivileged upload receiver
Requires=crealab-upload-smoke.socket
After=crealab-upload-smoke.socket
[Service]
Type=simple
User=crealab-upload-http
Group=crealab-upload-http
ExecStartPre=/usr/bin/test ! -r $run/private/config.json
ExecStartPre=/usr/bin/test ! -r /mnt/intranet-backup-disk
ExecStartPre=/usr/bin/test ! -r /run/docker.sock
ExecStart=/usr/bin/python3 -I $run/code/launch.py http $run
WorkingDirectory=$run/code
UMask=0077
NoNewPrivileges=yes
PrivateTmp=yes
PrivateDevices=yes
ProtectSystem=strict
ProtectHome=yes
ProtectKernelTunables=yes
ProtectKernelModules=yes
ProtectControlGroups=yes
RestrictNamespaces=yes
RestrictSUIDSGID=yes
RestrictAddressFamilies=AF_UNIX AF_INET
IPAddressDeny=any
IPAddressAllow=localhost
CapabilityBoundingSet=
InaccessiblePaths=$run/private /mnt/intranet-backup-disk -/run/docker.sock -/etc/crealab-backup -/var/lib/crealab-backup -/etc/crealab-disk-pilot -/run/crealab-disk-pilot.sock
MemoryMax=96M
MemorySwapMax=0
TasksMax=16
CPUQuota=50%
Restart=no
UNIT
systemd-analyze verify /run/systemd/system/crealab-upload-smoke.socket /run/systemd/system/crealab-upload-smoke.service /run/systemd/system/crealab-upload-http-smoke.service
systemctl daemon-reload
systemctl start crealab-upload-smoke.socket crealab-upload-smoke.service
systemctl start crealab-upload-http-smoke.service
for i in $(seq 1 15); do
  systemctl is-active --quiet crealab-upload-smoke.service
  systemctl is-active --quiet crealab-upload-http-smoke.service
  if [[ "$(ss -H -lnt 'sport = :8794' | awk '{print $4}')" == 127.0.0.1:8794 ]]; then break; fi
  sleep 1
done
[[ "$(ss -H -lnt 'sport = :8794' | awk '{print $4}')" == 127.0.0.1:8794 ]]
pid=$(systemctl show -p MainPID --value crealab-upload-http-smoke.service)
[[ "$(ps -o uid= -p "$pid" | tr -d ' ')" == "$(id -u crealab-upload-http)" ]]
[[ "$(stat -c '%a:%U:%G' "$run/broker.sock")" == 660:root:crealab-upload-http ]]
echo "PASS: receptor no-root; socket 0660; loopback exclusivo; disco, claves y Docker inaccesibles al HTTP"
python3 -I "$run/code/launch.py" smoke "$run"
echo "PASS: prueba de integración de escritura real completa"
