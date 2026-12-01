#!/usr/bin/env python3
"""Verify live gateway and a private R2 video without storing bytes or credentials."""
import getpass
import hashlib
import json
import pathlib
import re
import shlex
import sys
import urllib.error
import urllib.parse
import urllib.request

BASE = 'https://xfleqorozycfdmefdejs.supabase.co'
GATEWAY = 'https://storage-api.innova-space-edu.cl'
R2_HOST = '84ed45de70a021c365e93b960c406d48.r2.cloudflarestorage.com'

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

OPENER = urllib.request.build_opener(NoRedirect())
def request(url, headers=None, payload=None, method=None, timeout=90):
    return OPENER.open(urllib.request.Request(url, headers=headers or {},
        data=None if payload is None else json.dumps(payload).encode(),
        method=method), timeout=timeout)

def read_env():
    path = pathlib.Path.home()/'.config/innova-storage-dell/storage.env'
    if not path.is_file() or path.is_symlink():
        raise RuntimeError('Configuración local no disponible')
    env = {}
    for line in path.read_text().splitlines():
        line = line.strip().removeprefix('export ')
        if not line or line.startswith('#') or '=' not in line:
            continue
        k, v = line.split('=',1)
        if k.strip() not in ('SUPABASE_URL','SUPABASE_PUBLISHABLE_KEY'):
            continue
        parts = shlex.split(v, comments=True)
        if len(parts) == 1:
            env[k.strip()] = parts[0]
    if env.get('SUPABASE_URL') != BASE or not env.get('SUPABASE_PUBLISHABLE_KEY','').startswith('sb_publishable_'):
        raise RuntimeError('Configuración de otro proyecto')
    return env['SUPABASE_PUBLISHABLE_KEY']

def expected_status(url, status, headers=None, method='GET'):
    try:
        with request(url, headers=headers, method=method) as res:
            actual = res.status
    except urllib.error.HTTPError as exc:
        actual = exc.code
        exc.close()
    if actual != status:
        raise RuntimeError('HTTP inesperado: ' + str(actual))

def main():
    if len(sys.argv)!=4 or not re.fullmatch(r'[a-f0-9-]{36}',sys.argv[1]) or not re.fullmatch(r'[a-f0-9]{64}',sys.argv[3]):
        raise RuntimeError('Uso: script.py EVIDENCE_UUID SIZE SHA256')
    evidence, size, expected = sys.argv[1], int(sys.argv[2]), sys.argv[3]
    if not 0 < size <= 100_000_000:
        raise RuntimeError('Tamaño fuera de límites')
    endpoint = GATEWAY + '/v1/evidences/' + evidence + '/authorize'
    with request(GATEWAY+'/healthz') as res:
        health=json.load(res)
    if health.get('enabled') is not True or health.get('provider') != 'innova-storage-dell':
        raise RuntimeError('Gateway no disponible')
    expected_status(endpoint,401,method='POST')
    print('PASS: gateway público saludable; solicitud sin JWT rechazada',flush=True)
    key=read_env()
    email=input('Correo de cuenta autorizada CreaLab: ').strip()
    password=getpass.getpass('Contraseña (no visible): ')
    token=None
    try:
        with request(BASE+'/auth/v1/token?grant_type=password',
                     {'apikey':key,'Content-Type':'application/json'},
                     {'email':email,'password':password}) as res:
            token=json.load(res)['access_token']
    finally:
        del password, email
    try:
        auth={'Authorization':'Bearer '+token}
        with request(endpoint,headers=auth,method='POST') as res:
            entry=json.load(res)
        if entry.get('expires_in')!=60 or entry.get('size_bytes')!=size:
            raise RuntimeError('Metadatos inesperados')
        url=entry.get('url','')
        parsed=urllib.parse.urlsplit(url)
        if parsed.scheme!='https' or parsed.netloc!=R2_HOST or not parsed.path.startswith('/innova-crealab/evidencias/') or urllib.parse.parse_qs(parsed.query).get('X-Amz-Expires')!=['60']:
            raise RuntimeError('Destino firmado inesperado')
        print('PASS: sesión real, RLS, registro privado y autorización de 60 segundos',flush=True)
        with request(url,headers={'Range':'bytes=0-1023','Accept-Encoding':'identity'}) as res:
            if res.status!=206 or res.headers.get('Content-Range')!='bytes 0-1023/'+str(size) or len(res.read(1025))!=1024:
                raise RuntimeError('Range no válido')
        print('PASS: R2 HTTP 206, lectura parcial de video',flush=True)
        sha=hashlib.sha256(); total=0
        with request(url,headers={'Accept-Encoding':'identity'}) as res:
            while True:
                chunk=res.read(1024*1024)
                if not chunk: break
                total+=len(chunk)
                if total>size: raise RuntimeError('Archivo mayor que el registro')
                sha.update(chunk)
        if total!=size or sha.hexdigest()!=expected:
            raise RuntimeError('Integridad SHA256 incorrecta')
        print('PASS: video completo, '+str(total)+' bytes y SHA256 correcto; no se guardó copia local',flush=True)
    finally:
        # Revoke only the newly created session, not other user sessions.
        if token:
            try:
                with request(BASE+'/auth/v1/logout?scope=local',
                             headers={'apikey':key,'Authorization':'Bearer '+token},
                             method='POST') as res: pass
            except Exception:
                print('AVISO: no se pudo cerrar la sesión de prueba; token no persistido',flush=True)

if __name__=='__main__':
    try:
        main()
    except urllib.error.HTTPError as exc:
        print('FAIL: HTTP '+str(exc.code),file=sys.stderr)
        sys.exit(1)
    except Exception as exc:
        # Never print request URLs, JWTs or response bodies.
        print('FAIL: '+(str(exc) if isinstance(exc,RuntimeError) else type(exc).__name__),file=sys.stderr)
        sys.exit(1)
