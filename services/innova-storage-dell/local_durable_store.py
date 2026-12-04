"""Staged Dell-only immutable storage core; independent from legacy cloud sync.
Caller supplies authenticated/authorized IDs, real antivirus and authenticated encryption.
No HTTP listener, cloud API, deletion or production activation.
"""
import os
import fcntl
import hashlib
import json
import re
import stat
import tempfile
from pathlib import Path
from contextlib import contextmanager

MAX=100_000_000
UUID=re.compile(r'[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}')
SHA=re.compile(r'[a-f0-9]{64}')
BUCKETS=frozenset(('evidencias','creative-space','community-stories','project-public-assets','promedios-workbooks','seguimiento-fotos','message-attachments'))

def digest(data):return hashlib.sha256(data).hexdigest()
def check_id(value):
    if not isinstance(value,str) or not UUID.fullmatch(value):raise ValueError('invalid trusted id')
    return value
def fsync_dir(path):
    fd=os.open(path,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:os.fsync(fd)
    finally:os.close(fd)
def ensure_dir(path):
    if not path.exists():path.mkdir(mode=0o700)
    if path.is_symlink() or not path.is_dir():raise RuntimeError('invalid storage directory')
    fsync_dir(path.parent)
def read_file(path,limit):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW)
    with os.fdopen(fd,'rb') as stream:
        st=os.fstat(stream.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_size>limit:raise RuntimeError('invalid stored file')
        data=stream.read(limit+1)
    if len(data)>limit:raise RuntimeError('stored file exceeds limit')
    return data

class DurableStore:
    def __init__(self,mount,encrypt,decrypt,scan,require_mount=True):
        self.mount=Path(mount)
        self.encrypt=encrypt;self.decrypt=decrypt;self.scan=scan
        self.require_mount=require_mount
        self.active=self.mount/'CREALAB_STORAGE'/'local-v1'
        self.backup=self.mount/'CREALAB_BACKUP'/'local-v1'
        self.ready()
    def ready(self):
        if self.mount.is_symlink() or not self.mount.is_dir() or (self.require_mount and not os.path.ismount(self.mount)):
            raise RuntimeError('external disk unavailable')
        for root in (self.active,self.backup):
            if root.parent.is_symlink() or not root.parent.is_dir():raise RuntimeError('existing storage root required')
            ensure_dir(root)
            for d in ('objects','refs'):ensure_dir(root/d)
    @contextmanager
    def locked(self):
        self.ready()
        fd=os.open(self.active/'.write.lock',os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
        try:
            if not stat.S_ISREG(os.fstat(fd).st_mode):raise RuntimeError('invalid lock')
            fcntl.flock(fd,fcntl.LOCK_EX)
            yield
        finally:os.close(fd)
    def write_once(self,path,data):
        if path.exists() or path.is_symlink():
            if read_file(path,len(data))!=data:raise RuntimeError('immutable conflict')
            return
        fd,tmp=tempfile.mkstemp(prefix='.pending-',dir=path.parent)
        try:
            with os.fdopen(fd,'wb') as f:
                f.write(data);f.flush();os.fsync(f.fileno())
            # All writers serialize using the shared lock; roots are private.
            if path.exists() or path.is_symlink():raise RuntimeError('unexpected concurrent file')
            os.replace(tmp,path)
            fsync_dir(path.parent)
        finally:
            if os.path.exists(tmp):os.unlink(tmp)
    def cipher(self,plain):
        value=self.encrypt(plain)
        if not isinstance(value,bytes) or not value or len(value)>len(plain)+2_000_000 or value==plain:
            raise RuntimeError('invalid ciphertext')
        if self.decrypt(value,len(plain))!=plain:raise RuntimeError('encryption roundtrip failed')
        return value
    def stored_ref(self,path):
        blob=read_file(path,65536)
        raw=self.decrypt(blob,16384)
        if not isinstance(raw,bytes) or len(raw)>16384:raise RuntimeError('invalid reference')
        return json.loads(raw),blob
    def put(self,upload_id,actor_id,resource_id,bucket,filename,mime,data):
        # IDs are trusted only after external authorization; this is not an auth API.
        check_id(upload_id);check_id(actor_id);check_id(resource_id)
        if bucket not in BUCKETS or not isinstance(data,bytes) or not 0<len(data)<=MAX:
            raise ValueError('invalid upload')
        if not isinstance(filename,str) or not 1<=len(filename)<=255 or '/' in filename or '\\' in filename or any(ord(c)<32 or ord(c)==127 for c in filename):
            raise ValueError('invalid filename')
        if not isinstance(mime,str) or not re.fullmatch(r'[a-zA-Z0-9.+-]+/[a-zA-Z0-9.+-]+',mime) or len(mime)>128:
            raise ValueError('invalid MIME')
        plain_sha=digest(data)
        meta={'version':1,'upload_id':upload_id,'actor_id':actor_id,'resource_id':resource_id,'bucket':bucket,
              'filename':filename,'mime':mime,'size':len(data),'sha256':plain_sha}
        # Scanner must explicitly confirm clean. Exceptions/unknown results fail closed.
        if self.scan(data) is not True:raise RuntimeError('scan not clean')
        with self.locked():
            active_obj=self.active/'objects'/(plain_sha+'.gpg')
            backup_obj=self.backup/'objects'/(plain_sha+'.gpg')
            existing=[p for p in (active_obj,backup_obj) if p.exists() or p.is_symlink()]
            if existing:
                encrypted=read_file(existing[0],MAX+2_000_000)
                if self.decrypt(encrypted,len(data))!=data:raise RuntimeError('existing object integrity failed')
            else:encrypted=self.cipher(data)
            meta['encrypted_sha256']=digest(encrypted)
            ar=self.active/'refs'/(upload_id+'.json.gpg')
            br=self.backup/'refs'/(upload_id+'.json.gpg')
            existing_refs=[p for p in (ar,br) if p.exists() or p.is_symlink()]
            if existing_refs:
                previous,ref_cipher=self.stored_ref(existing_refs[0])
                if previous!=meta:raise RuntimeError('upload id conflict')
            else:ref_cipher=self.cipher(json.dumps(meta,sort_keys=True,separators=(',',':')).encode())
            # Backup object and reference are durable before active reference publication.
            self.write_once(backup_obj,encrypted)
            self.write_once(active_obj,encrypted)
            self.write_once(br,ref_cipher)
            self.write_once(ar,ref_cipher)
            return dict(meta)
    def get(self,upload_id,actor_id,resource_id,bucket,expected_sha,*,expected_meta=None):
        # The caller must authorize the resource before invoking this method.
        check_id(upload_id);check_id(actor_id);check_id(resource_id)
        if bucket not in BUCKETS or not isinstance(expected_sha,str) or not SHA.fullmatch(expected_sha):raise ValueError('invalid reference')
        with self.locked():
            meta,blob=self.stored_ref(self.active/'refs'/(upload_id+'.json.gpg'))
            if any(meta.get(k)!=v for k,v in {'version':1,'upload_id':upload_id,'actor_id':actor_id,'resource_id':resource_id,'bucket':bucket,'sha256':expected_sha}.items()):
                raise LookupError('reference mismatch')
            # Cross-check the independently authorized immutable publication ledger.
            if expected_meta is not None:
                if type(expected_meta) is not dict or set(expected_meta)!={'size','mime','filename','encrypted_sha256'}:
                    raise ValueError('invalid expected metadata')
                if any(meta.get(k)!=v for k,v in expected_meta.items()):
                    raise LookupError('publication metadata mismatch')
            size=meta.get('size')
            if type(size) is not int or not 0<size<=MAX:raise RuntimeError('invalid size')
            encrypted=read_file(self.active/'objects'/(expected_sha+'.gpg'),MAX+2_000_000)
            if digest(encrypted)!=meta.get('encrypted_sha256'):raise RuntimeError('ciphertext integrity failed')
            data=self.decrypt(encrypted,size)
            if not isinstance(data,bytes) or len(data)!=size or digest(data)!=expected_sha:raise RuntimeError('plaintext integrity failed')
            return data
