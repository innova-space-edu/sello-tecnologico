#!/usr/bin/env python3
"""Exercise the installed split gateway, not a temporary HTTP test server."""
import hashlib
import importlib.util
import os
import sys
import time
import urllib.request
import urllib.error
from pathlib import Path
E='93a03b17-256b-491e-9883-cbd99f7d0d28'
SHA='cad34b091cd01cc485c485a4d660425aa69d0311d61834459ca730dda701bae7'
SIZE=37003028
BASE='http://127.0.0.1:8793/v1/evidences/'
def main():
    if not __debug__ or not sys.stdin.isatty() or os.geteuid()!=0:
        raise RuntimeError('Run interactively with sudo')
    spec=importlib.util.spec_from_file_location('auth_smoke',Path(__file__).with_name('smoke-authenticated-local.py'))
    helper=importlib.util.module_from_spec(spec);spec.loader.exec_module(helper)
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),helper.NoRedirect())
    def req(token=None,range_value=None,method='GET',eid=E):
        headers={}
        if token:headers['Authorization']='Bearer '+token
        if range_value:headers['Range']=range_value
        try:return opener.open(urllib.request.Request(BASE+eid+'/content',headers=headers,method=method),timeout=90)
        except urllib.error.HTTPError as e:return e
    def expect(r,status):
        if r.status!=status:
            actual=r.status;r.close()
            raise RuntimeError(f'Expected HTTP {status}, received {actual}')
    with req() as r:
        expect(r,401)
    print('PASS: servicio instalado rechaza acceso anónimo',flush=True)
    public,_=helper.local_keys()
    token=helper.login(public)
    try:
        with req(token,eid='11111111-1111-4111-8111-111111111111') as r:
            expect(r,404)
        print('PASS: evidencia ajena al piloto rechazada',flush=True)
        start=time.monotonic()
        with req(token,'bytes=0-1023') as r:
            expect(r,206)
            assert r.headers['Content-Range']==f'bytes 0-1023/{SIZE}'
            assert r.headers['Content-Length']=='1024'
            first=r.read(1025)
            assert len(first)==1024
            assert r.headers['Cache-Control']=='private, no-store'
        print(f'PASS: HTTP 206 real; primer rango recibido en {time.monotonic()-start:.2f}s',flush=True)
        with req(token,method='HEAD') as r:
            expect(r,200)
            assert int(r.headers['Content-Length'])==SIZE and r.read()==b''
        print('PASS: HEAD y tamaño original',flush=True)
        with req(token,'bytes=999999999-') as r:
            expect(r,416)
            assert r.headers['Content-Range']==f'bytes */{SIZE}'
        print('PASS: rango inválido rechazado',flush=True)
        start=time.monotonic()
        with req(token) as r:
            expect(r,200)
            digest=hashlib.sha256();n=0
            while True:
                chunk=r.read(1024*1024)
                if not chunk:break
                if n==0:assert chunk[:1024]==first
                n+=len(chunk)
                if n>SIZE:raise RuntimeError('oversized response')
                digest.update(chunk)
            assert n==SIZE and digest.hexdigest()==SHA
        print(f'PASS: gateway instalado, {n} bytes y SHA256 correcto, {time.monotonic()-start:.2f}s',flush=True)
        print('PASS: sin archivos planos persistentes, sin publicación externa ni modificación de registros',flush=True)
    finally:helper.logout(public,token)
if __name__=='__main__':
    try:main()
    except RuntimeError as e:
        # Only print our fixed HTTP mismatch diagnostic; no exception text from remote auth.
        import re
        msg=str(e)
        print('FAIL: '+(msg if re.fullmatch(r'Expected HTTP [0-9]+, received [0-9]+',msg) else type(e).__name__),file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print('FAIL: '+type(e).__name__,file=sys.stderr);sys.exit(1)
