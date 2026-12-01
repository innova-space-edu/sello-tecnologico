"""Local pilot runtime, split Unix-socket broker and unprivileged HTTP frontend.
No Funnel configuration, write/upload endpoint, or cloud storage reads.
"""
import argparse
import hashlib
import json
import os
import pwd
import socket
import stat
import threading
from pathlib import Path
from local_broker import serve_one,request,read_reply
from local_http import BoundedServer,make_handler

SOCKET='/run/crealab-disk-pilot.sock'
HTTP_USER='crealab-disk-http'
CONFIG='/etc/crealab-disk-pilot/config.json'
PORT=8793
PILOT_IDS=frozenset((
    '521601d9-4e34-467e-bc31-a9c5391cb338',
    '93a03b17-256b-491e-9883-cbd99f7d0d28',
    '4e7ccea7-3f90-4f3f-bf07-0ce8b127c3cc',
    'e0d7fa0e-462f-4d3e-b439-11067c5a0b3c',
    '35128210-7c7c-42c9-bec8-113b068fa02c',
))
def load_config():
    p=Path(CONFIG)
    st=p.lstat()
    if not stat.S_ISREG(st.st_mode) or st.st_uid!=0 or st.st_mode&0o077:
        raise RuntimeError('unsafe config')
    cfg=json.loads(p.read_text())
    if set(cfg)!= {'public_key','secret_key'} or not cfg['public_key'].startswith('sb_publishable_') or not cfg['secret_key'].startswith('sb_secret_'):
        raise RuntimeError('wrong config')
    return cfg

def broker():
    from local_catalog import load_active,resolve,ACTIVE,decrypt_bounded
    from local_read_auth import authorize,Denied
    if os.geteuid()!=0 or os.environ.get('LISTEN_PID')!=str(os.getpid()) or os.environ.get('LISTEN_FDS')!='1':
        raise RuntimeError('requires systemd socket activation')
    p=Path('/usr/local/lib/crealab-backup/backup.py')
    st=p.lstat()
    if not stat.S_ISREG(st.st_mode) or st.st_uid!=0 or st.st_mode&0o022:
        raise RuntimeError('backup module not trusted')
    cfg=load_config()
    index,b=load_active()
    uid=pwd.getpwnam(HTTP_USER).pw_uid
    if uid==0:raise RuntimeError('invalid http uid')
    listener=socket.socket(fileno=3)
    if listener.family!=socket.AF_UNIX or listener.getsockname()!=SOCKET:
        raise RuntimeError('wrong socket')
    def check(e,t):
        if e not in PILOT_IDS:raise Denied(404)
        return authorize(e,t,cfg['public_key'],cfg['secret_key'])
    def read(ref):
        return resolve(index,ref['bucket'],ref['key'],ref['sha256'],ref['size'],ACTIVE/'objects',b.digest,lambda p,n:decrypt_bounded(b.GPG,p,n))
    # A fixed single broker worker initially prevents parallel GPG amplification.
    print('READY: Dell-only pilot broker; catalog loaded',flush=True)
    while True:
        conn,_=listener.accept()
        with conn:
            try:serve_one(conn,uid,check,read)
            except (OSError,EOFError,ValueError):pass

def http():
    uid=pwd.getpwnam(HTTP_USER).pw_uid
    if os.geteuid()!=uid or uid==0:
        raise RuntimeError('HTTP reader must use dedicated non-root account')
    def check(e,t):
        from local_read_auth import Denied
        if e not in PILOT_IDS:raise Denied(404)
        return request(SOCKET,e,t,0)
    from local_tickets import TicketStore
    def metadata(e,t):
        from local_read_auth import Denied
        if e not in PILOT_IDS:raise Denied(404)
        return request(SOCKET,e,t,0,metadata_only=True)
    # Local pilot only. The frontend origin will be configured explicitly later.
    with BoundedServer(('127.0.0.1',PORT),make_handler(check,read_reply,transfers=1,tickets=TicketStore(),authorize_metadata=metadata),connections=4) as server:
        print('READY: local HTTP reader',flush=True)
        server.serve_forever()

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('mode',choices=('broker','http'))
    args=parser.parse_args()
    try:
        (broker if args.mode=='broker' else http)()
    except Exception as exc:
        print('FAIL: '+type(exc).__name__,flush=True)
        raise SystemExit(1)
