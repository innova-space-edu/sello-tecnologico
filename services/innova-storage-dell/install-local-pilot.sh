#!/usr/bin/env bash
# Local-only CreaLab pilot. Does not enable boot units or modify Funnel/other services.
set -euo pipefail
set +x
umask 077
[[ $EUID == 0 && -n "${SUDO_USER:-}" && "$SUDO_USER" != root ]] || { echo "Ejecuta con sudo desde la cuenta habitual"; exit 1; }
mountpoint -q /mnt/intranet-backup-disk
base="https://raw.githubusercontent.com/innova-space-edu/sello-tecnologico/299c1b150d1e72db3686890c7dd308013d1281e6/services/innova-storage-dell"
dest=/opt/crealab-disk-pilot
cfg=/etc/crealab-disk-pilot
unit=/etc/systemd/system
[[ ! -e "$dest" && ! -e "$cfg" ]] || { echo "FAIL: piloto ya existe; no se sobrescribe"; exit 1; }
for name in crealab-disk-pilot.socket crealab-disk-pilot.service crealab-disk-http-pilot.service; do
  [[ ! -e "$unit/$name" ]] || { echo "FAIL: unidad existente"; exit 1; }
done
if getent passwd crealab-disk-http >/dev/null || getent group crealab-disk-http >/dev/null; then
  echo "FAIL: cuenta reservada ya existe; no se modifica"; exit 1
fi
if ss -H -lnt 'sport = :8793' | grep -q .; then echo "FAIL: puerto 8793 ocupado"; exit 1; fi
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
for f in local_catalog.py local_read_auth.py local_http.py local_broker.py local_pilot_runtime.py; do
  curl --fail --silent --show-error --proto '=https' --max-time 30 "$base/$f" -o "$tmp/$f"
done
(cd "$tmp"; sha256sum -c <<'HASHES'
84003d97f09d4f6897cefb90b96d66643b0e1abb6a12599518b483256b3da8e6  local_catalog.py
400d4d98e700334adc60f56ab4ae14d54f2e275d4543e203156ed00694902835  local_read_auth.py
27a1e229368b7498d4802ea2c2cbbced8668f2ec72694b161bd7fcc20b54c3c0  local_http.py
c71a32971cb1db66154942153d83deffa321989cfee54380393ddb1d90da490e  local_broker.py
5a69b9106c7233ae1cff79d00f79c702b8cb7f5b6c971c2cfdd9bde65a2b4773  local_pilot_runtime.py
HASHES
)
# Extract only the two existing Supabase API keys, never source shell text.
python3 - "$SUDO_USER" "$tmp/config.json" <<'PY'
import pwd,sys,os,stat,json,shlex
from pathlib import Path
u=pwd.getpwnam(sys.argv[1])
p=Path(u.pw_dir)/'.config/innova-storage-dell/storage.env'
fd=os.open(p,os.O_RDONLY|os.O_NOFOLLOW)
with os.fdopen(fd) as f:
    st=os.fstat(f.fileno())
    if not stat.S_ISREG(st.st_mode) or st.st_uid!=u.pw_uid or st.st_mode&0o077:
        raise SystemExit('FAIL: permisos configuración existente')
    raw=f.read(65537)
    if len(raw)>65536:raise SystemExit('FAIL: configuración demasiado grande')
env={}
for line in raw.splitlines():
    line=line.strip().removeprefix('export ')
    if not line or line.startswith('#') or '=' not in line:continue
    k,v=line.split('=',1);k=k.strip()
    if k not in ('SUPABASE_URL','SUPABASE_PUBLISHABLE_KEY','SUPABASE_SECRET_KEY'):continue
    vals=shlex.split(v,comments=True)
    if len(vals)==1:env[k]=vals[0]
if env.get('SUPABASE_URL')!='https://xfleqorozycfdmefdejs.supabase.co' or not env.get('SUPABASE_PUBLISHABLE_KEY','').startswith('sb_publishable_') or not env.get('SUPABASE_SECRET_KEY','').startswith('sb_secret_'):
    raise SystemExit('FAIL: proyecto o claves incorrectos')
Path(sys.argv[2]).write_text(json.dumps(dict(public_key=env['SUPABASE_PUBLISHABLE_KEY'],secret_key=env['SUPABASE_SECRET_KEY'])))
PY
cat >"$tmp/crealab-disk-pilot.socket" <<'UNIT'
[Unit]
Description=CreaLab local pilot private broker socket
[Socket]
ListenStream=/run/crealab-disk-pilot.sock
SocketUser=root
SocketGroup=crealab-disk-http
SocketMode=0660
RemoveOnStop=yes
Backlog=4
UNIT
cat >"$tmp/crealab-disk-pilot.service" <<'UNIT'
[Unit]
Description=CreaLab local pilot encrypted disk broker
Requires=crealab-disk-pilot.socket
After=crealab-disk-pilot.socket
RequiresMountsFor=/mnt/intranet-backup-disk/CREALAB_STORAGE
[Service]
Type=simple
User=root
Group=root
ExecStart=/usr/bin/python3 -I /opt/crealab-disk-pilot/launch.py broker
WorkingDirectory=/opt/crealab-disk-pilot
UMask=0077
NoNewPrivileges=yes
PrivateTmp=yes
PrivateDevices=yes
ProtectSystem=strict
ProtectHome=read-only
ProtectKernelTunables=yes
ProtectKernelModules=yes
ProtectControlGroups=yes
RestrictSUIDSGID=yes
RestrictNamespaces=yes
RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6
CapabilityBoundingSet=CAP_DAC_READ_SEARCH
MemoryMax=400M
TasksMax=24
CPUQuota=75%
Restart=no
UNIT
cat >"$tmp/crealab-disk-http-pilot.service" <<'UNIT'
[Unit]
Description=CreaLab local pilot unprivileged HTTP reader
Requires=crealab-disk-pilot.socket
After=crealab-disk-pilot.socket
[Service]
Type=simple
User=crealab-disk-http
Group=crealab-disk-http
ExecStartPre=/usr/bin/test ! -r /etc/crealab-disk-pilot/config.json
ExecStartPre=/usr/bin/test ! -r /usr/local/lib/crealab-backup/backup.py
ExecStartPre=/usr/bin/test ! -r /mnt/intranet-backup-disk/CREALAB_STORAGE
ExecStart=/usr/bin/python3 -I /opt/crealab-disk-pilot/launch.py http
WorkingDirectory=/opt/crealab-disk-pilot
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
RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6
IPAddressDeny=any
IPAddressAllow=localhost
InaccessiblePaths=/mnt/intranet-backup-disk /etc/crealab-disk-pilot /usr/local/lib/crealab-backup -/etc/crealab-backup
CapabilityBoundingSet=
MemoryMax=400M
TasksMax=16
CPUQuota=50%
Restart=no
UNIT
cat >"$tmp/launch.py" <<'PY'
# Python isolated mode ignores user-site and environment; import only root-owned app dir.
import sys,runpy
sys.path.insert(0,'/opt/crealab-disk-pilot')
runpy.run_module('local_pilot_runtime',run_name='__main__')
PY
# No existing service/user/config is overwritten. Any failed pilot stops locally.
useradd --system --user-group --no-create-home --shell /usr/sbin/nologin crealab-disk-http
install -d -m 0755 "$dest"
install -d -m 0700 "$cfg"
install -m 0644 "$tmp/"*.py "$dest/"
install -m 0600 "$tmp/config.json" "$cfg/config.json"
install -m 0644 "$tmp/"*.service "$tmp/"*.socket "$unit/"
cleanup_fail() {
  systemctl stop crealab-disk-http-pilot.service crealab-disk-pilot.service crealab-disk-pilot.socket >/dev/null 2>&1 || true
  echo "FAIL: piloto detenido; archivos de diagnóstico conservados. No se modificó Funnel."
}
trap 'cleanup_fail; rm -rf "$tmp"' EXIT
systemd-analyze verify "$unit/crealab-disk-pilot.socket" "$unit/crealab-disk-pilot.service" "$unit/crealab-disk-http-pilot.service"
systemctl daemon-reload
systemctl start crealab-disk-pilot.socket
systemctl start crealab-disk-pilot.service
for i in $(seq 1 30); do
  if journalctl -u crealab-disk-pilot.service -b -n 20 --no-pager | grep -q 'READY: Dell-only pilot broker'; then break; fi
  systemctl is-active --quiet crealab-disk-pilot.service || exit 1
  sleep 1
done
journalctl -u crealab-disk-pilot.service -b -n 20 --no-pager | grep -q 'READY: Dell-only pilot broker'
systemctl start crealab-disk-http-pilot.service
url=http://127.0.0.1:8793/v1/evidences/93a03b17-256b-491e-9883-cbd99f7d0d28/content
status=000
for i in $(seq 1 10); do
  status=$(curl -sS --max-time 3 -o /dev/null -w '%{http_code}' "$url" 2>/dev/null || true)
  [[ "$status" == 401 ]] && break
  sleep 1
done
[[ "$status" == 401 ]]
systemctl is-active --quiet crealab-disk-http-pilot.service
pid=$(systemctl show -p MainPID --value crealab-disk-http-pilot.service)
[[ "$(ps -o uid= -p "$pid" | tr -d ' ')" == "$(id -u crealab-disk-http)" ]]
[[ "$(stat -c '%a:%U:%G' /run/crealab-disk-pilot.sock)" == 660:root:crealab-disk-http ]]
[[ "$(ss -H -lnt 'sport = :8793' | awk '{print $4}')" == 127.0.0.1:8793 ]]
echo "PASS: broker activo, HTTP no-root, aislamiento de secretos y disco, socket 0660, loopback y 401."
echo "PASS: piloto local iniciado; no habilitado al arranque; Funnel y producción intactos."
trap 'rm -rf "$tmp"' EXIT
