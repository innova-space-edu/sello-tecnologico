#!/usr/bin/env python3
"""One integrated operator smoke: installed write pilot, disposable PG17 ledger,
real GPG, signed Unix/HTTP reads via a separate non-root child. No production
Supabase access, no public routes, no actual user JWT. Auth is a synthetic
fixture; this does not replace a real browser/Supabase test."""
import base64, hashlib, hmac, json, os, pwd, re, secrets, selectors, socket
import subprocess, sys, tempfile, threading, time, urllib.request, uuid
from pathlib import Path
from http.client import HTTPConnection
ROOT=Path('/var/lib/crealab-upload-pilot-v5')
MOUNT=Path('/mnt/intranet-backup-disk')
COMMIT='50ec7e3c2baafafc61bbd1b2accfa4c8c08d1bdd'
BASE='https://raw.githubusercontent.com/innova-space-edu/sello-tecnologico/'+COMMIT+'/'
ORIGIN='https://crealab-test.invalid'
ACTOR='10000000-0000-0000-0000-000000000001'
OTHER='10000000-0000-0000-0000-000000000003'
PROJECT='20000000-0000-0000-0000-000000000001'
PUB='sb_publishable_fixture'
SECRET='sb_secret_fixture'
FILES={
 'scripts/test-innova-dell-evidence-publication.sh':'825f866e421ebb723ec51be7803e4791537f74c4',
 'scripts/innova-dell-evidence-publication.review.sql':'aa4dca4788187e96fba90ad86d243aedc0161a6e',
 'services/innova-storage-dell/local_signed_reader.py':'35477e17def03fd6f9536fbb272ac196c32eb230',
 'services/innova-storage-dell/local_read_capability.py':'228408d2e4d3c2a96c5a1196e45e98c12ca48e72',
 'services/innova-storage-dell/local_http.py':'59fe08873a078c0748411ed13fd33ba4da89e309',
 'services/innova-storage-dell/local_broker.py':'976644d0d3636528fa4934b8b16417348cfb9f3f',
 'services/innova-storage-dell/local_durable_store.py':'88b29bbbd92377efae1a2724c120d68451827a65',
 'services/innova-storage-dell/local_read_v1.py':'b361e117b31f0bb662e4e9bb85242ad39b36c172',
 'services/innova-storage-dell/local_read_auth.py':'8035ef0f05392de8b50391ac2f73634019a802bb',
 'services/innova-storage-dell/local_catalog.py':'432ba1cf3c5b0ba49ede4627acc5cfe5bd18afce',
 'services/innova-storage-dell/local_upload_grant.py':'55e52672df7b39fc7599fc45d2ffaf3f16baf807',
}
SERVICES=('crealab-disk-http-pilot.service','crealab-upload-http-pilot-v5.service',
 'crealab-upload-pilot-v5.service','crealab-storage-sync.timer',
 'crealab-backup-database.timer','crealab-backup-objects.timer')
def check(ok,msg):
    if not ok:raise RuntimeError(msg)
def out(*cmd,input=None,timeout=60):
    r=subprocess.run(cmd,input=input,text=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=timeout)
    if r.returncode:raise RuntimeError('command failed: '+cmd[0]+' '+(cmd[1] if len(cmd)>1 else ''))
    return r.stdout
def b64(data):return base64.urlsafe_b64encode(data).rstrip(b'=').decode()
def dec(s):return base64.urlsafe_b64decode(s+'='*(-len(s)%4))
def lit(s):
    if not isinstance(s,str) or '\x00' in s:raise ValueError('SQL fixture')
    return "'"+s.replace("'","''")+"'"
def sign(scope,key,now=None):
    now=int(time.time()) if now is None else now
    claim={'v':1,'aud':'crealab-dell-read',**scope,'iat':now,'exp':now+60}
    p=b64(json.dumps(claim,separators=(',',':')).encode())
    return p+'.'+b64(hmac.digest(bytes.fromhex(key),('crealab-read-v1.'+p).encode(),'sha256'))
def download(work):
    for path,expected in FILES.items():
        with urllib.request.urlopen(BASE+path,timeout=30) as r:
            check(r.geturl()==BASE+path,'unexpected redirect')
            raw=r.read(262145)
        check(len(raw)<=262144,'oversize source')
        check(hashlib.sha1(f'blob {len(raw)}\0'.encode()+raw).hexdigest()==expected,'Git blob mismatch')
        p=work/Path(path).name;p.write_bytes(raw);p.chmod(0o644)
        if p.suffix=='.py':compile(raw,p.name,'exec')
    print('PASS: pinned source integrity',flush=True)
def http_child(work,sock):
    sys.path.insert(0,str(work))
    from local_signed_reader import signed_http_handler
    from local_http import BoundedServer
    check(os.geteuid()==pwd.getpwnam('crealab-upload-http').pw_uid and os.geteuid()!=0,'wrong HTTP identity')
    check(not os.access(ROOT/'private'/'config.json',os.R_OK),'HTTP can read private config')
    check(not os.access(ROOT/'private'/'gpg.pass',os.R_OK),'HTTP can read GPG passphrase')
    check(not os.access('/var/run/docker.sock',os.W_OK),'HTTP has Docker access')
    with BoundedServer(('127.0.0.1',0),signed_http_handler(str(sock),0,[ORIGIN]),connections=2) as s:
        print(s.server_port,flush=True)
        s.serve_forever()
def main():
    check(os.geteuid()==0,'sudo required')
    check(os.path.ismount(MOUNT),'external disk unavailable')
    check(ROOT.is_dir() and not ROOT.is_symlink(),'pilot missing')
    before=json.loads(out('tailscale','serve','status','--json'))
    for service in SERVICES:out('systemctl','is-active','--quiet',service)
    out('docker','image','inspect','postgres:17-alpine')
    user=pwd.getpwnam('crealab-upload-http')
    check(user.pw_uid!=0,'invalid HTTP uid')
    name='crealab-integrated-'+secrets.token_hex(8)
    created=False; child=None; listener=None; worker=None
    stop=threading.Event()
    with tempfile.TemporaryDirectory(prefix='crealab-integrated-',dir='/run') as d:
        work=Path(d)
        try:
            download(work)
            # Copy only reviewed source, never installed keys or fixture tokens.
            script=work/'smoke_integrated_pilot.py'
            script.write_bytes(Path(__file__).read_bytes());script.chmod(0o644)
            work.chmod(0o755)
            sys.path.insert(0,str(ROOT/'code'));sys.path.insert(0,str(work))
            from local_upload_smoke_runtime import cfg,store,issue,post
            from local_signed_reader import serve_signed
            from local_read_auth import Denied
            from local_read_v1 import PREFIX
            conf=cfg(ROOT)
            scratch=Path(conf['scratch'])
            check(scratch.parent==MOUNT and scratch.name=='.crealab-upload-pilot-v5' and not scratch.is_symlink(),'unexpected pilot scratch')
            storage=store(ROOT,conf)
            print('=== 1. Disposable PostgreSQL, no network ===',flush=True)
            out('docker','create','--pull','never','--name',name,'--network','none','--memory','384m','--cpus','1',
                '--tmpfs','/var/lib/postgresql/data:rw,size=256m','-e','POSTGRES_HOST_AUTH_METHOD=trust','postgres:17-alpine')
            created=True
            out('docker','start',name)
            for _ in range(60):
                r=subprocess.run(['docker','exec',name,'pg_isready','-h','127.0.0.1','-U','postgres'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                if r.returncode==0:break
                time.sleep(1)
            else:raise RuntimeError('disposable DB not ready')
            def sql(statement):
                return out('docker','exec','-i',name,'psql','-X','-qAt','-v','ON_ERROR_STOP=1','-U','postgres',input=statement).strip()
            fixture=(work/'test-innova-dell-evidence-publication.sh').read_text()
            setup=fixture.split("psql_local <<'SQL'\n",1)[1].split('\nSQL\n',1)[0]
            check('create table public.evidences' in setup,'fixture format')
            sql(setup)
            migration=(work/'innova-dell-evidence-publication.review.sql').read_text()
            sql(migration);sql(migration)
            sql("""
alter table public.profiles add column role text not null default 'estudiante';
insert into public.profiles(id,blocked) values ('10000000-0000-0000-0000-000000000003',false);
alter table public.profiles enable row level security;
grant select on public.profiles to authenticated;
create policy fixture_profile_self on public.profiles for select to authenticated using (id=auth.uid());
drop policy fixture_all on public.evidences;
create policy fixture_owner_read on public.evidences for select to authenticated using (created_by=auth.uid());
""")
            print('PASS: actual publication SQL and owner-scoped fixture RLS',flush=True)
            print('=== 2. Real upload on installed isolated pilot ===',flush=True)
            evidence=str(uuid.uuid4())
            data=(('CreaLab integrated synthetic '+evidence+'\n').encode()*32768)[:1048576]
            claims,grant=issue(conf,data,ACTOR,PROJECT,evidence)
            check(len(data)==1048576,'size')
            status,response=post(data,grant)
            check(status==200,'upload failed')
            payload,signature=response['receipt'].split('.')
            expected=hmac.digest(bytes.fromhex(conf['receipt_key']),('crealab-receipt-v1.'+payload).encode(),'sha256')
            check(hmac.compare_digest(dec(signature),expected),'receipt signature')
            receipt=json.loads(dec(payload))
            check(receipt['aud']=='crealab-dell-receipt' and receipt['operation']=='create' and receipt['exp']>int(time.time()),'receipt scope')
            for field in ('upload_id','actor_id','project_id','resource_id','bucket','filename','mime','size','sha256'):
                check(receipt[field]==claims[field],'receipt mismatch')
            check(response['upload_id']==claims['upload_id'] and response['evidence_id']==evidence,'response scope')
            for location in (storage.active,storage.backup):
                obj=location/'objects'/(claims['sha256']+'.gpg')
                ref=location/'refs'/(claims['upload_id']+'.json.gpg')
                check(ref.is_file() and hashlib.sha256(obj.read_bytes()).hexdigest()==receipt['encrypted_sha256'],'durable copy')
            print('PASS: real HTTP -> ClamAV -> GPG -> signed receipt and two copies',flush=True)
            print('=== 3. Publish verified receipt in disposable PostgreSQL ===',flush=True)
            args=[lit(receipt[k]) for k in ('actor_id','project_id','resource_id','upload_id','filename','mime')]+[str(receipt['size']),lit(receipt['sha256']),lit(receipt['encrypted_sha256']),lit('{"title":"Integrated synthetic pilot","type":"documento"}')+'::jsonb']
            statement='set role service_role; select public.innova_dell_publish_evidence('+','.join(args)+');'
            check(sql(statement)=='published','publication failed')
            check(sql(statement)=='already_published','publication retry')
            check(sql('select count(*) from public.innova_dell_evidence_uploads;')=='1','ledger duplication')
            print('PASS: actual atomic publication and retry',flush=True)
            print('=== 4. Non-root HTTP and peer-checked Unix broker ===',flush=True)
            key=secrets.token_hex(32)
            tokens={'.'.join(secrets.token_urlsafe(24) for _ in range(3)):actor for actor in (ACTOR,OTHER)}
            token=next(t for t,u in tokens.items() if u==ACTOR)
            other=next(t for t,u in tokens.items() if u==OTHER)
            def fetch(path,headers,query=None):
                # Auth deliberately synthetic. All profile/evidence/ledger rows come from real SQL.
                if path=='/rest/v1/innova_dell_evidence_uploads':
                    check(headers=={'apikey':SECRET,'Accept':'application/json'},'ledger privilege boundary')
                    check(query['upload_id']=='eq.'+claims['upload_id'],'ledger scope')
                    return json.loads(sql('set role service_role; select coalesce(jsonb_agg(to_jsonb(x)),\'[]\'::jsonb) from (select upload_id,evidence_id,project_id,actor_id,filename,mime_type,size_bytes,sha256,encrypted_sha256 from public.innova_dell_evidence_uploads where upload_id='+lit(claims['upload_id'])+') x;'))
                raw=headers.get('Authorization','')
                uid=tokens.get(raw[7:]) if raw.startswith('Bearer ') else None
                if not uid or headers.get('apikey')!=PUB:raise Denied(401)
                if path=='/auth/v1/user':return {'id':uid}
                prefix='set role authenticated; set request.jwt.claim.sub='+lit(uid)+'; '
                if path=='/rest/v1/profiles':
                    check(query['id']=='eq.'+uid,'profile scope')
                    q='select role,blocked from public.profiles where id='+lit(uid)
                elif path=='/rest/v1/evidences':
                    check(query['id']=='eq.'+evidence,'evidence scope')
                    q='select id,project_id,created_by,file_url,file_name,file_size,file_type from public.evidences where id='+lit(evidence)
                else:raise Denied(503)
                return json.loads(sql(prefix+"select coalesce(jsonb_agg(to_jsonb(x)),'[]'::jsonb) from ("+q+") x;"))
            sock=work/'reader.sock'
            listener=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
            listener.bind(str(sock));os.chown(sock,0,user.pw_gid);sock.chmod(0o660)
            listener.listen(4);listener.settimeout(.2)
            def broker_loop():
                while not stop.is_set():
                    try:conn,_=listener.accept()
                    except socket.timeout:continue
                    except OSError:break
                    with conn:
                        try:serve_signed(conn,user.pw_uid,storage,key,PUB,SECRET,fetch)
                        except (OSError,EOFError):pass
            worker=threading.Thread(target=broker_loop,daemon=True);worker.start()
            child=subprocess.Popen([sys.executable,'-I','-B',str(script),'--http',str(work),str(sock)],
                user=user.pw_uid,group=user.pw_gid,extra_groups=[],cwd=str(work),stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,text=True,env={'PATH':'/usr/bin:/bin','PYTHONDONTWRITEBYTECODE':'1'})
            with selectors.DefaultSelector() as sel:
                sel.register(child.stdout,selectors.EVENT_READ)
                check(bool(sel.select(10)),'HTTP startup timeout')
                port=int(child.stdout.readline().strip())
            check(0<port<65536 and child.poll() is None,'HTTP startup failed')
            print('PASS: separate unprivileged HTTP process, keys and Docker inaccessible',flush=True)
            path='/v1/local-v1/evidences/'+evidence+'/content'
            scope={'viewer_id':ACTOR,'evidence_id':evidence,'upload_id':claims['upload_id']}
            def request(method='GET',jwt=token,cap=None,headers=None):
                h={'Origin':ORIGIN}
                if jwt is not None:h['Authorization']='Bearer '+jwt
                if cap is not None:h['X-CreaLab-Read-Grant']=cap
                h.update(headers or {})
                c=HTTPConnection('127.0.0.1',port,timeout=90)
                try:
                    c.request(method,path,headers=h)
                    r=c.getresponse()
                    return r.status,dict(r.getheaders()),r.read(1048577)
                finally:c.close()
            def good():return sign(scope,key)
            s,h,b=request(cap=good())
            check(s==200 and b==data and h.get('Content-Type')=='application/octet-stream','full read')
            check(h.get('Cache-Control')=='private, no-store' and h.get('Access-Control-Allow-Origin')==ORIGIN,'HTTP privacy headers')
            s,h,b=request(cap=good(),headers={'Range':'bytes=0-31'})
            check(s==206 and b==data[:32],'range')
            check(request('HEAD',cap=good())[0]==200,'HEAD')
            check(request(jwt=None,cap=good())[0]==401,'anonymous')
            check(request()[0]==403,'missing grant')
            check(request(cap=good()+'!')[0]==403,'tamper')
            check(request(cap=sign(scope,key,int(time.time())-61))[0]==403,'expiry')
            check(request(jwt=other,cap=good())[0]==403,'wrong JWT')
            check(request(jwt=other,cap=sign({**scope,'viewer_id':OTHER},key))[0]==404,'RLS denied')
            check(request(cap=good(),headers={'Origin':'https://denied.invalid'})[0]==403,'origin denied')
            s,h,b=request('OPTIONS',jwt=None,headers={'Access-Control-Request-Method':'GET','Access-Control-Request-Headers':'authorization,x-crealab-read-grant'})
            check(s==204 and 'X-CreaLab-Read-Grant' in h.get('Access-Control-Allow-Headers',''),'preflight')
            sql('update public.profiles set blocked=true where id='+lit(ACTOR)+';')
            check(request(cap=good())[0]==403,'blocked user')
            sql('update public.profiles set blocked=false where id='+lit(ACTOR)+';')
            print('PASS: real encrypted HTTP full/range/HEAD, CORS, JWT/grant, RLS, blocked user',flush=True)
            sql('delete from public.evidences where id='+lit(evidence)+';')
            check(request(cap=good())[0]==404,'deleted evidence served')
            check(sql(statement)=='archived','deleted evidence resurrected')
            check(sql('select count(*) from public.innova_dell_evidence_uploads;')=='1','ledger lost')
            print('PASS: deleted evidence inaccessible, retry does not resurrect it',flush=True)
        finally:
            if child:
                child.terminate()
                try:child.wait(timeout=10)
                except subprocess.TimeoutExpired:child.kill();child.wait()
            stop.set()
            if listener:listener.close()
            if worker:worker.join(timeout=90)
            if created:out('docker','rm','-f',name,timeout=30)
            check(not worker or not worker.is_alive(),'broker did not stop')
            check(json.loads(out('tailscale','serve','status','--json'))==before,'Funnel changed')
            for service in SERVICES:out('systemctl','is-active','--quiet',service)
            print('PASS: temporary DB/HTTP removed; existing services and Funnel intact',flush=True)
    print('PASS: V7.9 INTEGRATED PILOT (synthetic auth; no production DB; no public read service)',flush=True)
    print('One new synthetic file retained in existing pilot storage; no real evidence affected.',flush=True)
if __name__=='__main__':
    try:
        if len(sys.argv)==4 and sys.argv[1]=='--http':http_child(Path(sys.argv[2]),Path(sys.argv[3]))
        elif len(sys.argv)==1:main()
        else:raise RuntimeError('invalid arguments')
    except Exception as e:
        # No secrets, response bodies, or JWTs in logs.
        import traceback
        print('FAIL: '+type(e).__name__,flush=True)
        for f in traceback.extract_tb(e.__traceback__):
            print(f'{Path(f.filename).name}:{f.lineno} {f.name}',flush=True)
        raise SystemExit(1)
