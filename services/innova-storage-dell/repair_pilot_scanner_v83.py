#!/usr/bin/env python3
"""Repair ONLY the existing socket-activated CreaLab V5 write pilot's stale
ClamAV address. Retain its 1 MiB limit, keys, disk, deny-all policy and routes.
No change to Docker, antivirus settings, Supabase, or production services.
Owner executes locally as root. A new Docker IP change requires another repair."""
import os,sys,json,stat,ipaddress,subprocess,tempfile,hashlib,hmac,base64,uuid,time
from pathlib import Path
ROOT=Path('/var/lib/crealab-upload-pilot-v5')
CFG=ROOT/'private'/'config.json'
SERVICE='crealab-upload-pilot-v5.service'
SOCKET='crealab-upload-pilot-v5.socket'
HTTP='crealab-upload-http-pilot-v5.service'
DROP=Path('/etc/systemd/system')/(SERVICE+'.d')/'90-crealab-scanner-address.conf'
MOUNT=Path('/mnt/intranet-backup-disk')
class RepairCheck(RuntimeError):pass

def check(ok,msg):
    if not ok:raise RepairCheck(msg)
def run(*args,timeout=60):
    p=subprocess.run(args,text=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=timeout)
    if p.returncode:raise RuntimeError('command failed: '+args[0]+' '+args[1])
    return p.stdout.strip()
def prop(unit,name):
    return run('systemctl','show',unit,'-p',name,'--value')
def atomic(path,data,mode):
    fd,name=tempfile.mkstemp(prefix='.crealab-',dir=path.parent)
    try:
        with os.fdopen(fd,'wb') as f:
            os.fchmod(f.fileno(),mode);f.write(data);f.flush();os.fsync(f.fileno())
        os.replace(name,path)
        fd=os.open(path.parent,os.O_DIRECTORY)
        try:os.fsync(fd)
        finally:os.close(fd)
    finally:
        if os.path.exists(name):os.unlink(name)
def decode(s):return base64.urlsafe_b64decode(s+'='*(-len(s)%4))
def choose_scanner(old,nets,ping,report=print):
    """Prefer a unique verified endpoint in the original IPv4 subnet.
    If it disappeared, accept only a unique reachable endpoint overall.
    Never authorize an entire subnet, or guess between ambiguous endpoints."""
    reachable={}
    for name,entry in sorted(nets.items()):
        ip=entry.get('IPAddress')
        prefix=entry.get('IPPrefixLen')
        try:
            address=ipaddress.IPv4Address(ip)
            if type(prefix) is not int or not 1<=prefix<=32:
                raise ValueError('invalid prefix')
            subnet=ipaddress.IPv4Network((address,prefix),strict=False)
            if ping(str(address)):
                reachable[str(address)]=reachable.get(str(address),False) or old in subnet
                report('Scanner endpoint '+str(address)+'/'+str(prefix)+': PONG; original subnet='+str(old in subnet))
            else:report('Scanner endpoint '+str(address)+': invalid PING response')
        except (OSError,ValueError,RuntimeError) as exc:
            report('Scanner endpoint unavailable: '+type(exc).__name__)
    preferred=sorted(ip for ip,same in reachable.items() if same)
    report('Reachable endpoints='+str(len(reachable))+'; original subnet matches='+str(len(preferred)))
    if len(preferred)==1:return preferred[0]
    check(not preferred,'multiple reachable addresses in original subnet; no changes made')
    check(len(reachable)==1,'no unique reachable ClamAV endpoint; no changes made')
    return next(iter(reachable))

def main():
    check(os.geteuid()==0,'root required')
    check(os.path.ismount(MOUNT),'disk not mounted')
    for p in (ROOT,ROOT/'private'):
        st=p.lstat();check(stat.S_ISDIR(st.st_mode) and st.st_uid==0 and not st.st_mode&0o022,'unsafe pilot directory')
    st=CFG.lstat()
    check(stat.S_ISREG(st.st_mode) and st.st_uid==0 and st.st_gid==0 and not st.st_mode&0o077 and st.st_size<=4096,'unsafe private config')
    sys.path.insert(0,str(ROOT/'code'))
    from local_upload_smoke_runtime import cfg,store,issue,post
    from local_clamd_stream import ClamdScanner
    from local_upload_grant import MAX
    check(MAX==1048576,'unexpected installed size limit')
    d=cfg(ROOT)
    old=ipaddress.IPv4Address(d['scanner_ip'])
    deny=prop(SERVICE,'IPAddressDeny')
    check(set(deny.split())=={'0.0.0.0/0','::/0'},'unexpected deny policy')
    check(prop(SERVICE,'IPAddressAllow')==str(old)+'/32','unexpected allow policy')
    check(prop(SERVICE,'ActiveState')=='inactive','broker not idle; do not interrupt active service')
    check(prop(SOCKET,'ActiveState')=='active','pilot socket not active')
    check(prop(HTTP,'ActiveState')=='active','pilot HTTP not active')
    check(prop(SERVICE,'LoadState')=='loaded','missing broker')
    check(not DROP.exists() and not DROP.is_symlink(),'repair drop-in already exists; inspect before modifying')
    check(not DROP.parent.is_symlink(),'unsafe drop-in directory')
    before=json.loads(run('tailscale','serve','status','--json'))
    check(run('docker','inspect','--type','container','--format','{{.State.Running}}','intranet-antivirus')=='true','antivirus stopped')
    nets=json.loads(run('docker','inspect','--type','container','--format','{{json .NetworkSettings.Networks}}','intranet-antivirus'))
    ip=choose_scanner(old,nets,lambda ip:ClamdScanner(ip).ping(),lambda s:print(s,flush=True))
    check(ip!=str(old),'scanner address already matches; no repair needed')
    # Prove the configured target belongs to this container and is actually ClamAV.
    check(ClamdScanner(ip).ping(),'scanner unavailable')
    print('PASS: current private ClamAV address verified; existing deny-all policy preserved',flush=True)
    # Root-only recovery copy; never display keys or transmit them to any connector.
    backup=Path(tempfile.mkdtemp(prefix='crealab-scanner-v83-',dir=ROOT/'private'))
    original=CFG.read_bytes()
    atomic(backup/'config.json',original,0o600)
    atomic(backup/'policy.txt',(str(old)+'/32\n'+deny+'\n').encode(),0o600)
    print('Recovery directory:',backup,flush=True)
    stopped=False;config_changed=False;drop_created=False
    try:
        # Stop only the idle pilot socket, not the antivirus or legacy reader.
        check(prop(SERVICE,'ActiveState')=='inactive','broker became active before repair')
        run('systemctl','stop',SOCKET)
        stopped=True
        check(prop(SERVICE,'ActiveState')=='inactive','broker became active; abort')
        new={**d,'scanner_ip':ip}
        config_changed=True
        atomic(CFG,(json.dumps(new,separators=(',',':'))+'\n').encode(),stat.S_IMODE(st.st_mode))
        DROP.parent.mkdir(mode=0o755,exist_ok=True)
        check(not DROP.exists() and not DROP.is_symlink(),'drop-in appeared concurrently')
        atomic(DROP,('[Service]\nIPAddressAllow=\nIPAddressAllow='+ip+'/32\n').encode(),0o644)
        drop_created=True
        run('systemctl','daemon-reload')
        check(prop(SERVICE,'IPAddressAllow')==ip+'/32','effective allow policy mismatch')
        check(set(prop(SERVICE,'IPAddressDeny').split())==set(deny.split()),'deny policy changed')
        run('systemctl','start',SOCKET)
        check(prop(SOCKET,'ActiveState')=='active','socket start failed')
        # Real write through existing HTTP and activated sandboxed broker.
        # A new small synthetic object is retained; no historical bytes are replaced.
        data=os.urandom(1048576)
        actor,project,evidence=(str(uuid.uuid4()) for _ in range(3))
        conf=cfg(ROOT);claims,grant=issue(conf,data,actor,project,evidence)
        status,result=post(data,grant)
        check(status==200,'pilot HTTP write failed')
        p,s=result['receipt'].split('.')
        expected=hmac.digest(bytes.fromhex(conf['receipt_key']),('crealab-receipt-v1.'+p).encode(),'sha256')
        check(hmac.compare_digest(decode(s),expected),'receipt signature mismatch')
        receipt=json.loads(decode(p))
        for k in ('upload_id','actor_id','project_id','resource_id','bucket','filename','mime','size','sha256'):
            check(receipt[k]==claims[k],'receipt scope mismatch')
        check(result['upload_id']==claims['upload_id'] and result['evidence_id']==evidence,'response scope mismatch')
        storage=store(ROOT,conf)
        check(storage.get(claims['upload_id'],actor,evidence,'evidencias',claims['sha256'])==data,'content mismatch')
        for location in (storage.active,storage.backup):
            obj=location/'objects'/(claims['sha256']+'.gpg')
            ref=location/'refs'/(claims['upload_id']+'.json.gpg')
            check(ref.is_file() and hashlib.sha256(obj.read_bytes()).hexdigest()==receipt['encrypted_sha256'],'copy mismatch')
        for unit in (HTTP,SOCKET,'crealab-disk-http-pilot.service','crealab-storage-sync.timer','crealab-backup-database.timer','crealab-backup-objects.timer'):
            check(prop(unit,'ActiveState')=='active','existing service inactive: '+unit)
        check(json.loads(run('tailscale','serve','status','--json'))==before,'Funnel changed externally')
        print('PASS: real HTTP -> sandboxed broker -> ClamAV -> GPG -> two copies -> signed receipt',flush=True)
        print('PASS: existing services and Funnel unchanged; 1 MiB limit retained',flush=True)
    except BaseException:
        if config_changed or drop_created:
            print('ROLLBACK: restoring previous pilot policy and configuration',flush=True)
            run('systemctl','stop',SOCKET)
            run('systemctl','stop',SERVICE)
            atomic(CFG,original,stat.S_IMODE(st.st_mode))
            if drop_created:DROP.unlink()
            run('systemctl','daemon-reload')
            check(prop(SERVICE,'IPAddressAllow')==str(old)+'/32','rollback policy mismatch')
            run('systemctl','start',SOCKET)
            check(prop(SOCKET,'ActiveState')=='active','rollback socket failed')
            print('PASS: previous config and socket restored; stale IP still requires repair',flush=True)
        elif stopped:
            run('systemctl','start',SOCKET)
            print('PASS: socket restored without config changes',flush=True)
        raise
    print('PASS: V8.3 persistent pilot repair; one synthetic upload retained',flush=True)
    print('NOTE: fixed address survives service restart, but must be reconciled after another Docker IP change.',flush=True)
if __name__=='__main__':
    try:main()
    except Exception as e:
        print('FAIL: '+type(e).__name__+((' — '+str(e)) if isinstance(e,RepairCheck) else ''),flush=True)
        import traceback
        for f in traceback.extract_tb(e.__traceback__):print(f'{Path(f.filename).name}:{f.lineno} {f.name}',flush=True)
        raise SystemExit(1)
