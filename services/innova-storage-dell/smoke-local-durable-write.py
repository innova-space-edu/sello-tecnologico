#!/usr/bin/env python3
"""Real host smoke using existing GPG keys and ClamAV, synthetic data only.
Creates an isolated temporary directory on the actual external disk, removed on exit.
No changes to active storage, backup catalogs, containers, network or Supabase.
"""
import hashlib,os,sys,tempfile,uuid
from pathlib import Path
from local_write_adapters import GPGAdapter,scan_result,scan_clean
from local_durable_store import DurableStore
MOUNT=Path('/mnt/intranet-backup-disk')
def main():
    if os.geteuid()!=0 or not os.path.ismount(MOUNT):raise RuntimeError('sudo and mounted external disk required')
    # Standard harmless antivirus test signature; never persisted or executed.
    eicar=b'X5O!P%@AP[4\\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*'
    clean=b'CreaLab synthetic write test\n'*4096
    if scan_result(clean)!='clean':raise RuntimeError('clean scanner check failed')
    print('PASS: ClamAV confirma archivo sintético limpio',flush=True)
    if scan_result(eicar)!='infected':raise RuntimeError('EICAR not detected')
    print('PASS: ClamAV detecta firma de prueba EICAR',flush=True)
    gpg=GPGAdapter()
    uid,actor,resource,second=(str(uuid.uuid4()) for _ in range(4))
    with tempfile.TemporaryDirectory(prefix='.crealab-write-smoke-',dir=MOUNT) as scratch:
        root=Path(scratch)
        (root/'CREALAB_STORAGE').mkdir(mode=0o700);(root/'CREALAB_BACKUP').mkdir(mode=0o700)
        store=DurableStore(root,gpg.encrypt,gpg.decrypt,scan_clean,require_mount=False)
        ref=store.put(uid,actor,resource,'evidencias','fixture.txt','text/plain',clean)
        assert ref['sha256']==hashlib.sha256(clean).hexdigest()
        assert store.get(uid,actor,resource,'evidencias',ref['sha256'])==clean
        for location in (store.active,store.backup):
            obj=location/'objects'/(ref['sha256']+'.gpg')
            assert gpg.decrypt(obj.read_bytes(),len(clean))==clean
            assert (location/'refs'/(uid+'.json.gpg')).is_file()
        print('PASS: GPG real, objeto y referencia cifrados en dos copias; SHA256 correcto',flush=True)
        assert store.put(uid,actor,resource,'evidencias','fixture.txt','text/plain',clean)==ref
        updated=store.put(second,actor,resource,'evidencias','fixture.txt','text/plain',clean+b'new')
        assert store.get(uid,actor,resource,'evidencias',ref['sha256'])==clean
        assert store.get(second,actor,resource,'evidencias',updated['sha256'])==clean+b'new'
        print('PASS: reintento idempotente y reemplazo conserva versión anterior',flush=True)
        bad=str(uuid.uuid4())
        try:store.put(bad,actor,resource,'evidencias','test.txt','text/plain',eicar)
        except RuntimeError:pass
        else:raise RuntimeError('infected upload accepted')
        for location in (store.active,store.backup):
            assert not (location/'refs'/(bad+'.json.gpg')).exists()
            assert not (location/'objects'/(hashlib.sha256(eicar).hexdigest()+'.gpg')).exists()
        print('PASS: archivo de prueba detectado no se guarda en ninguna copia',flush=True)
    print('PASS: prueba real de escritura en disco externo; temporales retirados; sin cambios de producción',flush=True)
if __name__=='__main__':
    try:
        if not __debug__:raise RuntimeError('assertions required')
        main()
    except Exception as e:
        print('FAIL: '+type(e).__name__,file=sys.stderr);sys.exit(1)
