"""Dell-only catalog resolver. No HTTP, no cloud requests, no untrusted disk paths.
Caller must authenticate and authorize the logical object before calling resolve().
"""
import hashlib
import json
import re
import os
import importlib.util
from pathlib import Path
from collections import Counter
import subprocess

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


PROJECT = 'xfleqorozycfdmefdejs'
MOUNT = Path('/mnt/intranet-backup-disk')
ACTIVE = MOUNT/'CREALAB_STORAGE'
BUCKETS = {'evidencias','creative-space','community-stories','project-public-assets',
           'promedios-workbooks','seguimiento-fotos','message-attachments'}
HEX = re.compile(r'[a-f0-9]{64}')

def sha_ok(s):
    return isinstance(s,str) and HEX.fullmatch(s) is not None

def safe_key(s):
    if not isinstance(s,str) or not s or len(s)>2048 or '\\' in s or any(ord(c)<32 or ord(c)==127 for c in s):
        raise ValueError('invalid key')
    if any(p in ('','.','..') for p in s.split('/')):
        raise ValueError('invalid key')
    return s

def build_index(catalog):
    if catalog.get('project')!=PROJECT or not isinstance(catalog.get('objects'),list):
        raise ValueError('wrong catalog')
    index={}
    for r in catalog['objects']:
        source,bucket,key=r['source'],r['bucket'],safe_key(r['path'])
        if source=='r2' and bucket=='innova-crealab' and key.startswith('evidencias/'):
            bucket,key='evidencias',safe_key(key[len('evidencias/'):])
        elif source!='supabase' or bucket not in BUCKETS:
            raise ValueError('unexpected source')
        if not sha_ok(r['sha256']) or not sha_ok(r['encrypted_sha256']) or type(r['size']) is not int or r['size']<0:
            raise ValueError('invalid metadata')
        meta=(r['sha256'],r['size'],r['encrypted_sha256'])
        if (bucket,key) in index and index[bucket,key]!=meta:
            raise ValueError('conflicting copies')
        index[bucket,key]=meta
    return index

def resolve(index,bucket,key,expected_sha,expected_size,root,digest,decrypt,limit=100_000_000):
    if bucket not in BUCKETS or not sha_ok(expected_sha) or type(expected_size) is not int or not 0<=expected_size<=limit:
        raise ValueError('invalid trusted reference')
    meta=index.get((bucket,safe_key(key)))
    if not meta or meta[:2]!=(expected_sha,expected_size):
        raise LookupError('no verified reference')
    root=Path(root)
    if root.is_symlink() or not root.is_dir():
        raise RuntimeError('invalid object directory')
    obj=root/(expected_sha+'.gpg')
    if obj.is_symlink() or not obj.is_file() or digest(obj)!=meta[2]:
        raise RuntimeError('encrypted integrity failed')
    data=decrypt(obj,expected_size)
    if not isinstance(data,bytes) or len(data)!=expected_size or hashlib.sha256(data).hexdigest()!=expected_sha:
        raise RuntimeError('plaintext integrity failed')
    return data

def load_active():
    if os.geteuid()!=0 or not os.path.ismount(MOUNT):
        raise RuntimeError('external disk must be mounted; sudo required for audit')
    for p in (ACTIVE,ACTIVE/'objects',ACTIVE/'catalogs'):
        if p.is_symlink() or not p.is_dir(): raise RuntimeError('invalid storage path')
    spec=importlib.util.spec_from_file_location('backup','/usr/local/lib/crealab-backup/backup.py')
    b=importlib.util.module_from_spec(spec);spec.loader.exec_module(b)
    if b.REF!=PROJECT: raise RuntimeError('wrong backup project')
    catalogs=sorted(p for p in (ACTIVE/'catalogs').glob('*.json.gpg') if re.fullmatch(r'\d{8}T\d{12}Z\.json\.gpg',p.name) and p.is_file() and not p.is_symlink())
    if not catalogs: raise RuntimeError('no active catalog')
    p=catalogs[-1]
    catalog=json.loads(decrypt_bounded(b.GPG,p,16*1024*1024))
    if catalog.get('created_utc','')+'.json.gpg'!=p.name: raise RuntimeError('wrong catalog timestamp')
    return build_index(catalog),b

def audit():
    index,b=load_active()
    seen={}
    counts=Counter()
    for (bucket,key),(sha,size,cipher) in index.items():
        counts[bucket]+=1
        if sha in seen:
            if seen[sha]!=(size,cipher): raise RuntimeError('inconsistent digest')
            continue
        obj=ACTIVE/'objects'/(sha+'.gpg')
        if obj.is_symlink() or not obj.is_file() or b.digest(obj)!=cipher:
            raise RuntimeError('encrypted integrity failed')
        seen[sha]=(size,cipher)
    print('PASS: logical objects='+str(len(index))+' unique encrypted objects='+str(len(seen)))
    print('Buckets: '+json.dumps(dict(sorted(counts.items()))))
    print('PASS: verified encrypted SHA256; no network, no deletion, no production changes')
if __name__=='__main__':
    audit()
