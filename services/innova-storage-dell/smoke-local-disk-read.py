#!/usr/bin/env python3
"""CreaLab: local encrypted disk read pilot, no cloud requests or production changes."""
import hashlib
import hmac
import importlib.util
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.request import Request, build_opener, ProxyHandler
from urllib.error import HTTPError

MOUNT = Path('/mnt/intranet-backup-disk')
ACTIVE = MOUNT / 'CREALAB_STORAGE'
REF = 'xfleqorozycfdmefdejs'
PILOT = 'evidencias/6a7f8f82-15a3-4940-ba99-2851eb3a20a7/1787928016385.mov'
EXPECTED = 'cad34b091cd01cc485c485a4d660425aa69d0311d61834459ca730dda701bae7'
SIZE = 37003028
MAX = 100_000_000

def sha(data):
    return hashlib.sha256(data).hexdigest()

def parse_range(value, size):
    if value is None:
        return 0, size-1, 200
    m = re.fullmatch(r'bytes=(\d*)-(\d*)', value)
    if not m or not size or not any(m.groups()):
        raise ValueError('range')
    a, b = m.groups()
    if not a:
        n = int(b)
        if n <= 0: raise ValueError('range')
        return max(0,size-n),size-1,206
    start = int(a)
    end = min(size-1,int(b)) if b else size-1
    if start >= size or end < start: raise ValueError('range')
    return start,end,206

def handler(data, token):
    class Reader(BaseHTTPRequestHandler):
        def log_message(self, *args): pass
        def do_GET(self): self.serve(False)
        def do_HEAD(self): self.serve(True)
        def serve(self, head):
            if self.path != '/pilot':
                self.send_error(404); return
            if not hmac.compare_digest(self.headers.get('Authorization',''), 'Bearer '+token):
                self.send_error(401); return
            try:
                start,end,status = parse_range(self.headers.get('Range'), len(data))
            except (ValueError, OverflowError):
                self.send_response(416)
                self.send_header('Content-Range',f'bytes */{len(data)}')
                self.send_header('Content-Length','0')
                self.end_headers(); return
            self.send_response(status)
            self.send_header('Content-Type','video/quicktime')
            self.send_header('Cache-Control','private, no-store')
            self.send_header('X-Content-Type-Options','nosniff')
            self.send_header('Accept-Ranges','bytes')
            self.send_header('Content-Length',str(end-start+1))
            if status==206:
                self.send_header('Content-Range',f'bytes {start}-{end}/{len(data)}')
            self.end_headers()
            if not head:
                view=memoryview(data)
                for pos in range(start,end+1,1024*1024):
                    self.wfile.write(view[pos:min(end+1,pos+1024*1024)])
    return Reader

def verify_http(data):
    token=secrets.token_urlsafe(32)
    server=HTTPServer(('127.0.0.1',0),handler(data,token))
    thread=threading.Thread(target=server.serve_forever,daemon=True)
    thread.start()
    url=f'http://127.0.0.1:{server.server_port}/pilot'
    opener=build_opener(ProxyHandler({}))
    auth={'Authorization':'Bearer '+token}
    def req(headers=None, method='GET'):
        return opener.open(Request(url,headers=headers or {},method=method),timeout=15)
    def deny(headers,status):
        try:
            with req(headers): raise AssertionError('Unexpected allowed request')
        except HTTPError as exc:
            if exc.code != status: raise
            exc.close()
    try:
        deny({},401)
        deny({**auth,'Range':'bytes=999999999-'},416)
        deny({**auth,'Range':'bytes=0-1,4-5'},416)
        with req(auth,'HEAD') as res:
            assert res.status==200 and int(res.headers['Content-Length'])==len(data) and res.read()==b''
        for value in ('bytes=0-15','bytes=16-','bytes=-16'):
            start,end,_=parse_range(value,len(data))
            with req({**auth,'Range':value}) as res:
                assert res.status==206 and res.headers['Content-Range']==f'bytes {start}-{end}/{len(data)}'
                assert res.read()==data[start:end+1]
        with req(auth) as res:
            digest=hashlib.sha256()
            count=0
            while True:
                chunk=res.read(1024*1024)
                if not chunk: break
                digest.update(chunk); count+=len(chunk)
            assert count==len(data) and digest.hexdigest()==sha(data)
    finally:
        server.shutdown(); thread.join(); server.server_close()

def decrypt_bounded(gpg,path,limit):
    if path.is_symlink() or not path.is_file(): raise RuntimeError('Missing local encrypted object')
    with subprocess.Popen(gpg+['--decrypt',str(path)],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL) as proc:
        try:
            data=proc.stdout.read(limit+1)
            if len(data)>limit:
                proc.kill(); proc.wait(); raise RuntimeError('Decrypted size exceeds limit')
            if proc.wait(timeout=30): raise RuntimeError('GPG failed')
            return data
        finally:
            if proc.poll() is None: proc.kill(); proc.wait()

def main():
    if not __debug__: raise RuntimeError('Do not disable assertions')
    verify_http(bytes(range(256))*8)
    print('PASS: pruebas HTTP sintéticas, token, HEAD, 206, 416 y SHA256',flush=True)
    if os.geteuid()!=0 or not os.path.ismount(MOUNT):
        raise RuntimeError('Require sudo and mounted external disk')
    if any(p.is_symlink() for p in (ACTIVE,ACTIVE/'objects',ACTIVE/'catalogs')):
        raise RuntimeError('Unexpected storage path')
    spec=importlib.util.spec_from_file_location('backup','/usr/local/lib/crealab-backup/backup.py')
    b=importlib.util.module_from_spec(spec);spec.loader.exec_module(b)
    if b.REF!=REF: raise RuntimeError('Wrong project')
    manifests=sorted(p for p in (ACTIVE/'catalogs').glob('*.json.gpg') if re.fullmatch(r'\d{8}T\d{12}Z\.json\.gpg',p.name) and p.is_file() and not p.is_symlink())
    if not manifests: raise RuntimeError('No active catalog')
    catalog=json.loads(decrypt_bounded(b.GPG,manifests[-1],16*1024*1024))
    if catalog.get('project')!=REF or catalog.get('created_utc')+'.json.gpg'!=manifests[-1].name:
        raise RuntimeError('Invalid catalog')
    rows=[r for r in catalog['objects'] if r['source']=='r2' and r['bucket']=='innova-crealab' and r['path']==PILOT]
    if len(rows)!=1: raise RuntimeError('Missing pilot in local catalog')
    row=rows[0]
    if row['sha256']!=EXPECTED or row['size']!=SIZE or SIZE>MAX:
        raise RuntimeError('Unexpected pilot metadata')
    obj=ACTIVE/'objects'/(EXPECTED+'.gpg')
    if obj.is_symlink() or not obj.is_file() or b.digest(obj)!=row['encrypted_sha256']:
        raise RuntimeError('Ciphertext integrity failed')
    data=decrypt_bounded(b.GPG,obj,SIZE)
    if len(data)!=SIZE or sha(data)!=EXPECTED: raise RuntimeError('Plaintext integrity failed')
    print(f'PASS: video real descifrado desde disco Dell, {SIZE} bytes, SHA256 correcto',flush=True)
    verify_http(data)
    print('PASS: HTTP 200/206, HEAD, rangos inválidos 416, acceso sin token 401, SHA256 de descarga local',flush=True)
    print('PASS: sin consultas R2/Supabase, sin archivos planos persistentes ni puertos públicos; servidor temporal cerrado.',flush=True)

if __name__=='__main__': main()
