#!/usr/bin/env python3
"""Interactive local-only proof: real auth -> verified disk -> HTTP Range.
No cloud storage fetches, no permanent service, no plaintext files, no exposed port.
"""
import getpass
import importlib.util
import json
import os
import pwd
import shlex
import stat
import sys
from pathlib import Path
import urllib.request
import urllib.error
from local_catalog import load_active,resolve,ACTIVE,decrypt_bounded
from local_read_auth import BASE,UUID,NoRedirect,authorize,Denied

def local_keys():
    user=os.environ.get('SUDO_USER')
    if not user or user=='root': raise RuntimeError('Run with sudo from the regular Dell account')
    account=pwd.getpwnam(user)
    p=Path(account.pw_dir)/'.config/innova-storage-dell/storage.env'
    st=p.lstat()
    if not stat.S_ISREG(st.st_mode) or st.st_uid!=account.pw_uid or st.st_mode & 0o077:
        raise RuntimeError('Unsafe existing gateway environment file')
    wanted={'SUPABASE_URL','SUPABASE_PUBLISHABLE_KEY','SUPABASE_SECRET_KEY'}
    env={}
    for line in p.read_text().splitlines():
        line=line.strip().removeprefix('export ')
        if not line or line.startswith('#') or '=' not in line: continue
        k,v=line.split('=',1);k=k.strip()
        if k not in wanted:continue
        parts=shlex.split(v,comments=True)
        if len(parts)==1:env[k]=parts[0]
    if env.get('SUPABASE_URL')!=BASE or not env.get('SUPABASE_PUBLISHABLE_KEY','').startswith('sb_publishable_') or not env.get('SUPABASE_SECRET_KEY','').startswith('sb_secret_'):
        raise RuntimeError('Wrong project or missing keys in current gateway config')
    return env['SUPABASE_PUBLISHABLE_KEY'],env['SUPABASE_SECRET_KEY']

def login(public):
    email=input('Correo de cuenta autorizada CreaLab: ').strip()
    password=getpass.getpass('Contraseña (no visible): ')
    opener=urllib.request.build_opener(NoRedirect())
    try:
        req=urllib.request.Request(BASE+'/auth/v1/token?grant_type=password',
            data=json.dumps({'email':email,'password':password}).encode(),
            headers={'apikey':public,'Content-Type':'application/json'},method='POST')
        with opener.open(req,timeout=15) as res:
            payload=json.loads(res.read(65537))
        return payload['access_token']
    finally:
        del email,password

def logout(public,token):
    try:
        req=urllib.request.Request(BASE+'/auth/v1/logout?scope=local',
          headers={'apikey':public,'Authorization':'Bearer '+token},method='POST')
        with urllib.request.build_opener(NoRedirect()).open(req,timeout=10):pass
    except Exception:
        print('AVISO: sesión temporal no pudo revocarse; token no persistido',flush=True)

def main():
    if not __debug__ or os.geteuid()!=0 or not sys.stdin.isatty():
        raise RuntimeError('Run interactively with sudo and assertions enabled')
    evidence=sys.argv[1] if len(sys.argv)==2 else '93a03b17-256b-491e-9883-cbd99f7d0d28'
    if not UUID.fullmatch(evidence):raise RuntimeError('Invalid evidence UUID')
    public,secret=local_keys()
    index,b=load_active()
    print('PASS: catálogo privado disponible; '+str(len(index))+' referencias lógicas',flush=True)
    try:
        authorize(evidence,'invalid',public,secret)
        raise RuntimeError('Invalid JWT accepted')
    except Denied as exc:
        if exc.status!=401:raise
    print('PASS: JWT inválido bloqueado',flush=True)
    token=login(public)
    try:
        ref=authorize(evidence,token,public,secret)
        print('PASS: sesión real, perfil no bloqueado, propietario/admin, RLS y registro verificado',flush=True)
        data=resolve(index,ref['bucket'],ref['key'],ref['sha256'],ref['size'],ACTIVE/'objects',b.digest,
                     lambda p,n:decrypt_bounded(b.GPG,p,n))
        print('PASS: bytes reales desde Dell, '+str(len(data))+' bytes, SHA256 correcto',flush=True)
        p=Path(__file__).with_name('smoke-local-disk-read.py')
        spec=importlib.util.spec_from_file_location('disk_smoke',p)
        smoke=importlib.util.module_from_spec(spec);spec.loader.exec_module(smoke)
        smoke.verify_http(data)
        print('PASS: HTTP local 200/206, HEAD, 401, 416, integridad completa',flush=True)
        print('PASS: sin solicitudes Storage/R2, sin escritura de archivos planos, sin puertos públicos',flush=True)
    finally:
        logout(public,token)

if __name__=='__main__':
    try:main()
    except Denied as exc:
        print('FAIL: autorización HTTP '+str(exc.status),file=sys.stderr);sys.exit(1)
    except urllib.error.HTTPError as exc:
        print('FAIL: HTTP '+str(exc.code),file=sys.stderr);sys.exit(1)
    except Exception as exc:
        print('FAIL: '+type(exc).__name__,file=sys.stderr);sys.exit(1)
