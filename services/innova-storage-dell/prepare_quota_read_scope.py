#!/usr/bin/env python3
"""Stage nine verified references in the existing Dell reader allowlist.
No enable flags, database mutations, public routing or Storage deletion.
"""
import ast, fcntl, hashlib, os, pathlib, shutil, stat, subprocess, sys, tempfile, time, urllib.request, urllib.error
OLD = ["521601d9-4e34-467e-bc31-a9c5391cb338","93a03b17-256b-491e-9883-cbd99f7d0d28","4e7ccea7-3f90-4f3f-bf07-0ce8b127c3cc","e0d7fa0e-462f-4d3e-b439-11067c5a0b3c","35128210-7c7c-42c9-bec8-113b068fa02c"]
NEW = ["6eaf54f1-25b7-4be9-a7ac-d3e9db241a1a","78570e09-2a95-47a7-844e-45ae6b2ed224","ffd596aa-a7af-4aa4-a335-577388e54661","dd945382-7d6f-4a03-af86-90363a507d93","f881bf71-2eb4-4adc-9758-de17edb2e8b9","868b1428-0978-4dc9-ab32-af899f55570a","a30f2f96-5db1-4ee3-bce7-f31315812643","468c2b98-90da-4bfe-981e-39fda95fd803","d3b19b72-24db-41a0-a668-4d4c5f93b8fa"]
ROOT=pathlib.Path("/opt/crealab-disk-pilot")
RUNTIME=ROOT/"local_pilot_runtime.py"
BROKER="crealab-disk-pilot.service"
HTTP="crealab-disk-http-pilot.service"
SOCKET="crealab-disk-pilot.socket"

def require(value,message):
    if not value: raise RuntimeError(message)

def digest(data): return hashlib.sha256(data).hexdigest()

def scope(source):
    tree=ast.parse(source)
    nodes=[n for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=="PILOT_IDS" for t in n.targets)]
    require(len(nodes)==1,"Unexpected allowlist declaration")
    n=nodes[0]
    require(len(n.targets)==1 and isinstance(n.value,ast.Call) and isinstance(n.value.func,ast.Name) and n.value.func.id=="frozenset" and len(n.value.args)==1 and not n.value.keywords,"Unexpected allowlist format")
    v=ast.literal_eval(n.value.args[0])
    require(isinstance(v,(list,tuple)) and all(isinstance(x,str) for x in v) and len(v)==len(set(v)),"Unexpected allowlist members")
    return n,set(v)

def expand(source):
    n,current=scope(source)
    require(current==set(OLD),"Installed scope differs; do not overwrite")
    lines=source.splitlines(keepends=True)
    require(n.col_offset==0 and lines[n.end_lineno-1].strip()=="))","Unexpected source layout")
    replacement="PILOT_IDS=frozenset((\n"+"".join("    "+repr(i)+",\n" for i in OLD+NEW)+"))\n"
    candidate="".join(lines[:n.lineno-1])+replacement+"".join(lines[n.end_lineno:])
    require(scope(candidate)[1]==set(OLD+NEW),"Candidate scope mismatch")
    # Every other AST node must be identical.
    before=ast.parse(source);after=ast.parse(candidate)
    before.body.remove(next(x for x in before.body if isinstance(x,ast.Assign) and any(isinstance(t,ast.Name) and t.id=="PILOT_IDS" for t in x.targets)))
    after.body.remove(next(x for x in after.body if isinstance(x,ast.Assign) and any(isinstance(t,ast.Name) and t.id=="PILOT_IDS" for t in x.targets)))
    require(ast.dump(before)==ast.dump(after),"Unrelated code change")
    return candidate

def command(*args):
    result=subprocess.run(args,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=60)
    require(result.returncode==0,"Command failed ("+str(result.returncode)+"): "+" ".join(args))

def unit_state(unit):
    return subprocess.check_output(["systemctl","show","-p","ActiveState","--value",unit],text=True,timeout=10).strip()

def trusted(p):
    s=p.lstat()
    require(s.st_uid==0 and not s.st_mode&0o022 and not p.is_symlink(),"Untrusted installed file")
    return s

def check_registry():
    sys.path.insert(0,str(ROOT))
    from local_pilot_runtime import load_config
    from local_read_auth import request_json
    cfg=load_config()
    rows=request_json("/rest/v1/innova_r2_evidence_registry",{"apikey":cfg["secret_key"],"Accept":"application/json"},{"select":"evidence_id,enabled","evidence_id":"in.("+",".join(NEW)+")","limit":"10"})
    require(isinstance(rows,list) and len(rows)==9 and {r["evidence_id"] for r in rows}==set(NEW) and all(r["enabled"] is False for r in rows),"Registry not exactly nine disabled rows")
    print("PASS: nine registry rows still disabled",flush=True)

def status(url,method="GET"):
    try:
        with urllib.request.urlopen(urllib.request.Request(url,method=method),timeout=4) as r:return r.status
    except urllib.error.HTTPError as e:return e.code
    except OSError:return 0

def health(require_broker=False):
    base="http://127.0.0.1:8793/v1/evidences/"
    for _ in range(20):
        if status(base+OLD[0]+"/content")==401:break
        time.sleep(.5)
    else:raise RuntimeError("Existing reader not ready")
    # Socket-activated broker can legitimately be inactive until authenticated traffic.
    for unit in (SOCKET,HTTP):
        state=unit_state(unit)
        require(state=="active",unit+": "+state)
    broker_state=unit_state(BROKER)
    print("Reader states: socket=active http=active broker="+broker_state,flush=True)
    require(broker_state in (("active",) if require_broker else ("active","inactive")),BROKER+": "+broker_state)
    listeners=subprocess.check_output(["ss","-H","-lnt","sport = :8793"],text=True).splitlines()
    require(len(listeners)==1 and listeners[0].split()[3]=="127.0.0.1:8793","Reader not loopback-only")
    for eid in OLD+NEW:
        require(status(base+eid+"/content")==401 and status(base+eid+"/ticket","POST")==401,"Anonymous denial failed")
    require(status(base+NEW[0]+"/media/"+"a"*43)==404,"Invalid ticket denial failed")
    print("PASS: existing and new IDs reject anonymous requests; invalid ticket rejected; loopback only",flush=True)

def atomic(data,mode):
    fd,name=tempfile.mkstemp(prefix=".quota-scope-",dir=ROOT)
    try:
        with os.fdopen(fd,"wb") as f:
            os.fchmod(f.fileno(),stat.S_IMODE(mode));f.write(data);f.flush();os.fsync(f.fileno())
        os.replace(name,RUNTIME)
    finally:
        if os.path.exists(name):os.unlink(name)

def main():
    require(os.geteuid()==0 and sys.argv[1:]==["--apply"],"Run with sudo and --apply")
    require(len(NEW)==9 and len(OLD)==5 and not set(NEW)&set(OLD),"Wrong scope")
    require(os.path.ismount("/mnt/intranet-backup-disk"),"External disk not mounted")
    require(stat.S_ISDIR(trusted(ROOT).st_mode),"Wrong runtime directory")
    info=trusted(RUNTIME)
    require(stat.S_ISREG(info.st_mode),"Wrong runtime file")
    for name in ("local_read_auth.py","local_broker.py","local_http.py","local_tickets.py","local_catalog.py","launch.py"):trusted(ROOT/name)
    with open("/run/lock/crealab-quota-read-scope.lock","a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        print("=== PRECHECK ===",flush=True)
        health()
        was_active=unit_state(BROKER)=="active"
        check_registry()
        original=RUNTIME.read_bytes()
        if scope(original.decode())[1]==set(OLD+NEW):
            print("PASS: scope already staged; no changes");return
        candidate=expand(original.decode()).encode()
        compile(candidate,RUNTIME.name,"exec")
        backup=pathlib.Path(tempfile.mkdtemp(prefix="crealab-quota-read-scope.",dir="/var/backups"))
        shutil.copy2(RUNTIME,backup/RUNTIME.name)
        require((backup/RUNTIME.name).read_bytes()==original,"Backup verification failed")
        print("Backup:",backup,flush=True)
        changed=False
        try:
            command("systemctl","stop",HTTP,BROKER)
            require(RUNTIME.read_bytes()==original,"Runtime changed concurrently")
            changed=True
            atomic(candidate,info.st_mode)
            require(digest(RUNTIME.read_bytes())==digest(candidate),"Installation integrity failed")
            command("systemctl","start",BROKER,HTTP)
            health(require_broker=True)
            check_registry()
        except BaseException:
            try:
                if changed:
                    command("systemctl","stop",HTTP,BROKER)
                    atomic(original,info.st_mode)
                    require(RUNTIME.read_bytes()==original,"Rollback integrity failed")
                if was_active:command("systemctl","start",BROKER)
                command("systemctl","start",HTTP)
                health(require_broker=was_active)
                print("Rollback: original reader restored",flush=True)
            except Exception:print("CRITICAL: inspect reader services; backup "+str(backup),file=sys.stderr)
            raise
        print("PASS: 5 existing + 9 staged IDs; runtime SHA256 "+digest(candidate),flush=True)
        print("PASS: no registry activation, no Funnel or unit modifications, no Storage deletion",flush=True)

if __name__=="__main__":
    try:main()
    except Exception as e:
        print("FAIL:",str(e) if isinstance(e,RuntimeError) else type(e).__name__,file=sys.stderr)
        sys.exit(1)
