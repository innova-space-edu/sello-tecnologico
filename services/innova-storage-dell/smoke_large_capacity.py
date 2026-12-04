#!/usr/bin/env python3
"""Read-only configuration and synthetic throughput benchmark. No live flags,
SQL, Funnel, services, credentials or real evidence modifications. Enlarged
limits exist ONLY inside this disposable Python process."""
import os, sys, json, secrets, time, subprocess, tempfile, hashlib, resource
from pathlib import Path
ROOT=Path('/var/lib/crealab-upload-pilot-v5')
MOUNT=Path('/mnt/intranet-backup-disk')
MiB=1024*1024
SIZES=(1,10,25,50)
def check(ok,msg):
    if not ok:raise RuntimeError(msg)
def run(*args,timeout=30):
    return subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,timeout=timeout,check=True).stdout
def main():
    check(os.geteuid()==0,'root required')
    check(os.path.ismount(MOUNT),'external disk missing')
    check(ROOT.is_dir() and not ROOT.is_symlink(),'pilot missing')
    sys.path.insert(0,str(ROOT/'code'))
    from local_upload_smoke_runtime import cfg
    import local_clamd_stream as clam
    import local_write_adapters as adapters
    from local_durable_store import DurableStore
    conf=cfg(ROOT)
    scratch=Path(conf['scratch'])
    check(scratch.parent==MOUNT and scratch.name=='.crealab-upload-pilot-v5' and not scratch.is_symlink(),'wrong scratch')
    check(os.statvfs(scratch).f_bavail*os.statvfs(scratch).f_frsize>512*MiB,'low disk space')
    mem=Path('/proc/meminfo').read_text()
    avail=int(next(x.split()[1] for x in mem.splitlines() if x.startswith('MemAvailable:')))*1024
    check(avail>=2*1024*MiB,'low memory')
    before=json.loads(run('tailscale','serve','status','--json'))
    print('=== 1. Scanner configuration (read only) ===',flush=True)
    # Only these numeric limit settings are printed, never configuration secrets.
    try:
        c=run('docker','exec','intranet-antivirus','clamconf','-n')
        for line in c.splitlines():
            if line.strip().startswith(('StreamMaxLength','MaxFileSize','MaxScanSize','MaxScanTime')):
                print(line.strip(),flush=True)
    except (subprocess.SubprocessError,OSError):
        print('Scanner configuration not available; live scan result only.',flush=True)
    # Temporarily extend the in-process adapter bounds, not installed source.
    clam.MAX=50*MiB
    adapters.SMOKE_MAX=50*MiB
    # Resolve only addresses currently belonging to the known antivirus container.
    # Docker bridge addresses may change on container restart. Never rewrite live config.
    check(run('docker','inspect','--type','container','--format','{{.State.Running}}','intranet-antivirus').strip()=='true','scanner container stopped')
    networks=json.loads(run('docker','inspect','--type','container','--format','{{json .NetworkSettings.Networks}}','intranet-antivirus'))
    ips=sorted({n.get('IPAddress') for n in networks.values() if n.get('IPAddress')})
    print('Configured scanner IP still assigned:',conf['scanner_ip'] in ips,flush=True)
    reachable=[]
    for ip in ips:
        try:
            candidate=clam.ClamdScanner(ip)
            if candidate.ping():reachable.append((ip,candidate))
        except (OSError,ValueError,RuntimeError):
            continue
    check(bool(reachable),'no reachable private ClamAV TCP/3310 on known container')
    ip,scanner=next(((a,s) for a,s in reachable if a==conf['scanner_ip']),reachable[0])
    print('PASS: current ClamAV TCP/3310 responds to PING',flush=True)
    print('Stored scanner address matches selected address:',ip==conf['scanner_ip'],flush=True)
    if ip!=conf['scanner_ip']:
        print('NOTICE: benchmark uses current container address only; persistent pilot still needs separate address/firewall review.',flush=True)
    rows=[]
    print('=== 2. Real scanner, GPG and two-copy storage ===',flush=True)
    with tempfile.TemporaryDirectory(prefix='crealab-v8-gpg-',dir='/run') as keys:
        home=Path(keys)/'gnupg';home.mkdir(mode=0o700)
        passfile=Path(keys)/'pass';passfile.write_text(secrets.token_hex(32));passfile.chmod(0o600)
        try:
            adapter=adapters.GPGAdapter(home,passfile)
            with tempfile.TemporaryDirectory(prefix='v8-benchmark-',dir=scratch) as d:
                p=Path(d)
                for name in ('CREALAB_STORAGE','CREALAB_BACKUP'):(p/name).mkdir(mode=0o700)
                # Unique scratch roots, separate key and synthetic random bytes.
                timings=[]
                def scan(data):
                    t=time.monotonic(); result=scanner.scan(data)
                    timings.append(('scan',round(time.monotonic()-t,3)))
                    if result!='clean':raise RuntimeError('scanner did not confirm clean')
                    return True
                storage=DurableStore(p,adapter.encrypt,adapter.decrypt,scan,require_mount=False)
                import uuid
                for size in SIZES:
                    data=secrets.token_bytes(size*MiB)
                    uid,actor,eid=(str(uuid.uuid4()) for _ in range(3))
                    digest=hashlib.sha256(data).hexdigest()
                    timings.clear()
                    try:
                        start=time.monotonic()
                        meta=storage.put(uid,actor,eid,'evidencias','synthetic.bin','application/octet-stream',data)
                        put=round(time.monotonic()-start,3)
                        start=time.monotonic()
                        recovered=storage.get(uid,actor,eid,'evidencias',digest)
                        get=round(time.monotonic()-start,3)
                        check(recovered==data,'content mismatch')
                        for loc in (storage.active,storage.backup):
                            obj=loc/'objects'/(digest+'.gpg')
                            ref=loc/'refs'/(uid+'.json.gpg')
                            check(ref.is_file() and hashlib.sha256(obj.read_bytes()).hexdigest()==meta['encrypted_sha256'],'copy mismatch')
                        row={'MiB':size,'scan_s':dict(timings).get('scan'),'store_s':put,'read_s':get,'status':'PASS'}
                        rows.append(row);print(json.dumps(row),flush=True)
                        del recovered
                    except Exception as e:
                        row={'MiB':size,'status':'FAIL','type':type(e).__name__,'scan_s':dict(timings).get('scan')}
                        rows.append(row);print(json.dumps(row),flush=True)
                        break
                    finally:del data
        finally:
            subprocess.run(['gpgconf','--homedir',str(home),'--kill','gpg-agent'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=10)
    check(json.loads(run('tailscale','serve','status','--json'))==before,'Funnel changed')
    print('=== 3. Summary ===',flush=True)
    print('Largest verified MiB:',max((r['MiB'] for r in rows if r['status']=='PASS'),default=0),flush=True)
    print('Peak Python RSS MiB:',round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,1),flush=True)
    print('PASS: temporary synthetic files/key removed; Funnel unchanged',flush=True)
    print('NOTE: no live size limit changed; no browser or external network benchmark.',flush=True)
    if len(rows)!=len(SIZES) or any(r['status']!='PASS' for r in rows):raise SystemExit(2)
if __name__=='__main__':
    try:main()
    except Exception as e:
        print('FAIL: '+type(e).__name__,flush=True)
        import traceback
        for frame in traceback.extract_tb(e.__traceback__):
            print(f'DIAGNOSTICO: {Path(frame.filename).name}:{frame.lineno} {frame.name}',flush=True)
        raise SystemExit(1)
