"""Transient local-only write integration smoke. No production paths or keys."""
import argparse
import base64
import hashlib
import hmac
from http.client import HTTPConnection
import json
import os
import pwd
import socket
import stat
import time
import uuid
from pathlib import Path
from local_clamd_stream import ClamdScanner
from local_write_adapters import GPGAdapter
from local_durable_store import DurableStore
from local_upload_broker import serve_upload,broker_session
from local_upload_http import make_split_handler
from local_http import BoundedServer
from local_upload_grant import HEX
MOUNT=Path('/mnt/intranet-backup-disk')
USER='crealab-upload-http'
PORT=8794

def cfg(root):
    if os.geteuid()!=0:raise RuntimeError('root broker only')
    p=root/'private'/'config.json'
    st=p.lstat()
    if not stat.S_ISREG(st.st_mode) or st.st_uid!=0 or st.st_mode&0o077 or st.st_size>4096:raise RuntimeError('unsafe config')
    d=json.loads(p.read_text())
    if set(d)!={'grant_key','receipt_key','scanner_ip','scratch'} or any(not isinstance(d[k],str) for k in d):
        raise RuntimeError('invalid config')
    if not all(HEX.fullmatch(d[k]) for k in ('grant_key','receipt_key')) or d['grant_key']==d['receipt_key']:
        raise RuntimeError('invalid keys')
    scratch=Path(d['scratch'])
    if not os.path.ismount(MOUNT) or scratch.parent!=MOUNT or not scratch.name.startswith('.crealab-upload-smoke-') or scratch.is_symlink() or not scratch.is_dir():
        raise RuntimeError('invalid scratch')
    return d

def store(root,d):
    gpg=GPGAdapter(root/'private'/'gnupg',root/'private'/'gpg.pass')
    scanner=ClamdScanner(d['scanner_ip'])
    return DurableStore(Path(d['scratch']),gpg.encrypt,gpg.decrypt,scanner.clean,require_mount=False)

def broker(root):
    if os.environ.get('LISTEN_PID')!=str(os.getpid()) or os.environ.get('LISTEN_FDS')!='1':
        raise RuntimeError('requires systemd socket')
    d=cfg(root)
    if not ClamdScanner(d['scanner_ip']).ping():raise RuntimeError('scanner unavailable')
    storage=store(root,d)
    uid=pwd.getpwnam(USER).pw_uid
    if uid==0:raise RuntimeError('invalid uid')
    listener=socket.socket(fileno=3)
    if listener.family!=socket.AF_UNIX or listener.getsockname()!=str(root/'broker.sock'):raise RuntimeError('wrong socket')
    print('READY: isolated local write broker',flush=True)
    while True:
        conn,_=listener.accept()
        with conn:serve_upload(conn,uid,d['grant_key'],d['receipt_key'],storage)

def http(root):
    uid=pwd.getpwnam(USER).pw_uid
    if uid==0 or os.geteuid()!=uid:raise RuntimeError('wrong HTTP uid')
    def begin(grant):return broker_session(str(root/'broker.sock'),grant,0)
    with BoundedServer(('127.0.0.1',PORT),make_split_handler(begin),connections=2) as server:
        print('READY: unprivileged upload HTTP',flush=True)
        server.serve_forever()

def b64(data):return base64.urlsafe_b64encode(data).rstrip(b'=').decode()
def issue(d,data,actor,project,resource,upload=None):
    now=int(time.time())
    c=dict(v=1,aud='crealab-dell-upload',bucket='evidencias',operation='create',actor_id=actor,project_id=project,
           resource_id=resource,upload_id=upload or str(uuid.uuid4()),filename='synthetic.txt',mime='text/plain',size=len(data),
           sha256=hashlib.sha256(data).hexdigest(),iat=now,exp=now+300)
    p=b64(json.dumps(c,separators=(',',':')).encode())
    return c,p+'.'+b64(hmac.digest(bytes.fromhex(d['grant_key']),('crealab-upload-v1.'+p).encode(),'sha256'))

def post(data,grant=None):
    headers={'Content-Type':'application/octet-stream'}
    if grant:headers['Authorization']='Bearer '+grant
    conn=HTTPConnection('127.0.0.1',PORT,timeout=200)
    try:
        conn.request('POST','/v1/uploads',data,headers)
        r=conn.getresponse();raw=r.read(16385)
        if len(raw)>16384:raise RuntimeError('unexpected response')
        return r.status,json.loads(raw)
    finally:conn.close()

def smoke(root):
    d=cfg(root)
    actor,project,resource=(str(uuid.uuid4()) for _ in range(3))
    data=(b'CreaLab synthetic write service fixture\n'*32768)[:1048576]
    claims,grant=issue(d,data,actor,project,resource)
    if post(data)[0]!=401:raise RuntimeError('anonymous upload not blocked')
    if post(data,grant[:-1]+'!')[0]!=401:raise RuntimeError('tampered grant not blocked')
    print('PASS: HTTP real rechaza acceso anónimo y firma manipulada',flush=True)
    changed=b'X'+data[1:]
    if post(changed,grant)[0]!=422:raise RuntimeError('invalid hash accepted')
    print('PASS: SHA256 incorrecto rechazado',flush=True)
    # Verify actual existing ClamAV detects a harmless standard test signature.
    eicar=b'X5O!P%@AP[4\\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*'
    scanner=ClamdScanner(d['scanner_ip'])
    if scanner.scan(eicar)!='infected':raise RuntimeError('scanner test failed')
    bad,badgrant=issue(d,eicar,actor,project,resource)
    status,result=post(eicar,badgrant)
    if status!=503 or 'receipt' in result:raise RuntimeError('infected upload accepted')
    storage=store(root,d)
    for location in (storage.active,storage.backup):
        if (location/'refs'/(bad['upload_id']+'.json.gpg')).exists() or (location/'objects'/(bad['sha256']+'.gpg')).exists():
            raise RuntimeError('infected data persisted')
    print('PASS: ClamAV privado detecta EICAR y bloquea guardado',flush=True)
    status,result=post(data,grant)
    if status!=200:raise RuntimeError('write failed')
    p,s=result['receipt'].split('.')
    expected=b64(hmac.digest(bytes.fromhex(d['receipt_key']),('crealab-receipt-v1.'+p).encode(),'sha256'))
    if not hmac.compare_digest(s,expected):raise RuntimeError('receipt signature mismatch')
    r=json.loads(base64.urlsafe_b64decode(p+'='*(-len(p)%4)))
    for k in ('upload_id','actor_id','project_id','resource_id','bucket','filename','mime','size','sha256'):
        if r[k]!=claims[k]:raise RuntimeError('receipt scope mismatch')
    if storage.get(claims['upload_id'],actor,resource,'evidencias',claims['sha256'])!=data:raise RuntimeError('content mismatch')
    for location in (storage.active,storage.backup):
        obj=location/'objects'/(claims['sha256']+'.gpg')
        ref=location/'refs'/(claims['upload_id']+'.json.gpg')
        if not obj.is_file() or not ref.is_file() or hashlib.sha256(obj.read_bytes()).hexdigest()!=r['encrypted_sha256']:raise RuntimeError('missing durable copy')
    print('PASS: HTTP -> socket -> ClamAV -> GPG -> dos copias -> comprobante firmado; 1 MiB',flush=True)
    status,again=post(data,grant)
    if status!=200 or again['upload_id']!=claims['upload_id'] or len(list((storage.active/'refs').glob('*.gpg')))!=1:
        raise RuntimeError('idempotency failed')
    print('PASS: reintento idempotente en servicio real',flush=True)

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('mode',choices=('broker','http','smoke'))
    ap.add_argument('root')
    a=ap.parse_args()
    root=Path(a.root)
    if root.parent!=Path('/run') or not root.name.startswith('crealab-upload-smoke.'):raise SystemExit('invalid runtime root')
    try:{'broker':broker,'http':http,'smoke':smoke}[a.mode](root)
    except Exception as e:
        print('FAIL: '+type(e).__name__,flush=True)
        import traceback
        for frame in traceback.extract_tb(e.__traceback__):
            print(
                f"DIAGNOSTICO: {Path(frame.filename).name}:"
                f"{frame.lineno} en {frame.name}",
                flush=True
            )
        raise SystemExit(1)
