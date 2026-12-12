#!/usr/bin/env python3
"""Final selective CreaLab quota relief. Exactly nine known objects.
Production API authorization and bounded reads precede Storage API removal.
No R2 deletion, no evidence or registry mutation; retain encrypted backups.
"""
import base64, time, importlib.util, subprocess, fcntl, getpass, hashlib, json, os, pathlib, re, signal, stat, sys, urllib.request, urllib.parse, urllib.error
ROWS = [
  [
    "6eaf54f1-25b7-4be9-a7ac-d3e9db241a1a",
    "d26fe332-2d4c-4ac1-947f-8bb5d2942a25/1788963210837.mp4",
    51317925,
    "eca574a2c8c78d311cc49c8ffee83e34984df779c53f46adce2668d4e9c72aac"
  ],
  [
    "78570e09-2a95-47a7-844e-45ae6b2ed224",
    "d26fe332-2d4c-4ac1-947f-8bb5d2942a25/1788360067536.mp4",
    43093640,
    "ca0f1278076bc7f704579ca4443ebfb6a58a04389abf4a94059a7c657d2ed3e3"
  ],
  [
    "ffd596aa-a7af-4aa4-a335-577388e54661",
    "0177fa7c-32e8-4aae-b341-af3c001e8a62/1788397648855.mov",
    32092262,
    "b810839236666fa8cc2b5f204b313538c8de7067aa0bff193a49f66cb8af5ca6"
  ],
  [
    "dd945382-7d6f-4a03-af86-90363a507d93",
    "0177fa7c-32e8-4aae-b341-af3c001e8a62/1788397709951.mov",
    29782076,
    "fee02229f477c6abeb333116d1544c4e7bf7bb1da8526f6427933ee97692fc58"
  ],
  [
    "f881bf71-2eb4-4adc-9758-de17edb2e8b9",
    "d26fe332-2d4c-4ac1-947f-8bb5d2942a25/1788962507051.mp4",
    21983538,
    "ee9976f61bf49e13a4d345a5dd3c4c963384e42033092442de56cdc452b3efb5"
  ],
  [
    "868b1428-0978-4dc9-ab32-af899f55570a",
    "0177fa7c-32e8-4aae-b341-af3c001e8a62/1787755947275.mov",
    18607106,
    "fccb9815e2b630a056dbe0acdca9ddd255106205e7cfd1c7673addd32139bc16"
  ],
  [
    "a30f2f96-5db1-4ee3-bce7-f31315812643",
    "4ab06137-29ab-4178-9be1-c4ae4068edfb/1788527522086.mp4",
    15083395,
    "d16ab41d679763018e1439f0530b553c4a6bba9814f9d20416ba27de6929af89"
  ],
  [
    "468c2b98-90da-4bfe-981e-39fda95fd803",
    "4ab06137-29ab-4178-9be1-c4ae4068edfb/1787930944572.mp4",
    12387460,
    "37b52d918786b3ece8db8289ede45407c7ade7303c24531b8d43ff6e12a24e32"
  ],
  [
    "d3b19b72-24db-41a0-a668-4d4c5f93b8fa",
    "0177fa7c-32e8-4aae-b341-af3c001e8a62/1788397919323.mov",
    12313151,
    "eba592f24ac1378f0b2119789f914e9b20a82b143a99acd9fe651b7080da251f"
  ]
]
BASE="https://xfleqorozycfdmefdejs.supabase.co"
LOCAL="http://127.0.0.1:8793"
PUBLIC="https://servidordebian.tailef3faa.ts.net:10000"
ROOT=pathlib.Path("/opt/crealab-disk-pilot")
EXPECTED_RUNTIME="f6e561c1ff3b84797c015264e4797559fbf7b5cf1a3b34851c4d21a2f5be07e3"
TOTAL=236660553
APP="https://sello-tecnologico.vercel.app"
EXPECTED_AUTH="ad36a4d2f111d85990d62dcf59e4bddd27aa0591f7bb3dffb56c0f3d415f6a5e"
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None
OPENER=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
def require(ok,msg):
    if not ok:raise RuntimeError(msg)
def open_request(url,headers=None,method="GET",body=None,timeout=30):
    return OPENER.open(urllib.request.Request(url,headers=headers or {},data=body,method=method),timeout=timeout)
def json_request(url,headers=None,method="GET",body=None):
    h=dict(headers or {})
    if body is not None:h["Content-Type"]="application/json"
    with open_request(url,h,method,None if body is None else json.dumps(body).encode()) as res:
        data=res.read(65537)
        require(len(data)<=65536,"Unexpected JSON response size")
        return json.loads(data) if data else None
def expect_status(url,code,headers=None,method="GET"):
    try:
        with open_request(url,headers,method) as res:got=res.status
    except urllib.error.HTTPError as e:got=e.code;e.close()
    require(got==code,"Expected HTTP "+str(code)+", got "+str(got))
def trusted(p):
    s=p.lstat()
    require(s.st_uid==0 and not s.st_mode&0o022 and not p.is_symlink(),"Untrusted installed file")
    return s
def config():
    p=pathlib.Path("/etc/crealab-disk-pilot/config.json")
    st=trusted(p)
    require(stat.S_ISREG(st.st_mode) and not st.st_mode&0o077,"Unsafe reader configuration")
    c=json.loads(p.read_text())
    require(set(c)=={"public_key","secret_key"} and c["public_key"].startswith("sb_publishable_") and c["secret_key"].startswith("sb_secret_"),"Unexpected configuration")
    return c
def login(c,email,password):
    data=json_request(BASE+"/auth/v1/token?grant_type=password",{"apikey":c["public_key"]},"POST",{"email":email,"password":password})
    token=data.get("access_token","")
    require(re.fullmatch(r"[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+",token) and len(token)<=8192,"Invalid session")
    # Reproduce the normal SSR session cookie from this real password login.
    # The existing proxy must still verify account status; do not bypass it.
    data.setdefault("expires_at",int(time.time())+int(data["expires_in"]))
    require(isinstance(data.get("refresh_token"),str) and isinstance(data.get("user"),dict),"Incomplete authenticated session")
    return token,session_cookie(data)
def session_cookie(session):
    name="sb-xfleqorozycfdmefdejs-auth-token"
    encoded="base64-"+base64.urlsafe_b64encode(json.dumps(session,separators=(",",":"),ensure_ascii=False).encode()).decode().rstrip("=")
    require(len(encoded)<=20000,"Unexpected session size")
    if len(encoded)<=3180:return name+"="+encoded
    return "; ".join(name+"."+str(i//3180)+"="+encoded[i:i+3180] for i in range(0,len(encoded),3180))
def logout(c,token):
    try:
        with open_request(BASE+"/auth/v1/logout?scope=local",{"apikey":c["public_key"],"Authorization":"Bearer "+token},"POST",b""):pass
    except Exception:print("AVISO: sesión temporal no pudo revocarse; no se guardó el token",flush=True)
def table_url(table,query):
    return BASE+"/rest/v1/"+table+"?"+urllib.parse.urlencode(query)
def registry_url(enabled=None):
    query={"select":"evidence_id,source_key,size_bytes,sha256,enabled,mime_type,legacy_url,project_id,created_by","evidence_id":"in.("+",".join(row[0] for row in ROWS)+")","limit":"10"}
    if enabled is not None:
        query.pop("limit")  # Exact ID filter; avoid PostgREST limited-update semantics.
        query["enabled"]="eq."+str(enabled).lower()
    return table_url("innova_r2_evidence_registry",query)
def registry(c):
    rows=json_request(registry_url(),{"apikey":c["secret_key"]})
    require(isinstance(rows,list) and len(rows)==9 and {r["evidence_id"] for r in rows}=={r[0] for r in ROWS},"Registry scope mismatch")
    index={r["evidence_id"]:r for r in rows}
    for eid,key,size,sha in ROWS:
        row=index[eid]
        require((row["source_key"],row["size_bytes"],row["sha256"])==(key,size,sha) and row["mime_type"] in ("video/mp4","video/quicktime","video/webm"),"Registry metadata changed")
    return index

def user_precheck(c,token,index):
    h={"apikey":c["public_key"],"Authorization":"Bearer "+token}
    user=json_request(BASE+"/auth/v1/user",h)
    uid=user.get("id","")
    require(re.fullmatch(r"[a-f0-9-]{36}",uid),"Invalid admin ID")
    profile=json_request(table_url("profiles",{"id":"eq."+uid,"select":"role,blocked","limit":"1"}),h)
    require(len(profile)==1 and profile[0]["role"] in ("admin","administrador") and profile[0]["blocked"] is False,"Requires active CreaLab administrator")
    rows=json_request(table_url("evidences",{"id":"in.("+",".join(index)+")","select":"id,project_id,created_by,file_url,file_size,file_type","limit":"10"}),h)
    require(len(rows)==9 and {r["id"] for r in rows}==set(index),"Admin RLS cannot read nine evidence rows")
    for r in rows:
        ref=index[r["id"]]
        require(all(r[a]==ref[b] for a,b in (("project_id","project_id"),("created_by","created_by"),("file_url","legacy_url"),("file_size","size_bytes"),("file_type","mime_type"))),"Live evidence metadata changed")
    print("PASS: real admin, RLS and registry metadata for all nine",flush=True)

def range_read(url,size,token=None):
    h={"Range":"bytes=0-15"}
    if token:h["Authorization"]="Bearer "+token
    with open_request(url,h,timeout=90) as res:
        require(res.status==206 and res.headers.get("Content-Range")==f"bytes 0-15/{size}" and len(res.read(17))==16,"Range response mismatch")

def catalog(b,root,folder):
    require(root.is_dir() and not root.is_symlink(),"Invalid backup root")
    d=root/folder
    require(d.is_dir() and not d.is_symlink(),"Invalid catalog folder")
    files=sorted(p for p in d.glob("*.json.gpg") if p.is_file() and not p.is_symlink())
    require(bool(files),"Missing encrypted catalog")
    data=json.loads(subprocess.check_output(b.GPG+["--decrypt",str(files[-1])],stderr=subprocess.DEVNULL))
    require(data.get("project")==b.REF,"Unexpected catalog project")
    return {(r["source"],r["bucket"],r["path"]):r for r in data["objects"]}
def verify_copies(b,sup,r2):
    for root,folder in [(b.MOUNT/"CREALAB_STORAGE","catalogs"),(b.MOUNT/"CREALAB_BACKUP","snapshots")]:
        index=catalog(b,root,folder)
        for eid,key,size,sha in ROWS:
            s=("supabase","evidencias",key);r=("r2",b.R2BUCKET,"evidencias/"+key)
            require(r in r2 and r in index,"Missing certified R2 reference")
            require(r2[r]["size"]==size and index[r]["size"]==size and index[r]["sha256"]==sha and b.fp(r2[r])==index[r]["fingerprint"],"R2 version changed")
            obj=root/"objects"/(sha+".gpg")
            require(not (root/"objects").is_symlink() and obj.is_file() and not obj.is_symlink() and b.digest(obj)==index[r]["encrypted_sha256"],"Encrypted backup changed")
            if s in sup:
                require(s in index and sup[s]["size"]==size and index[s]["size"]==size and index[s]["sha256"]==sha and b.fp(sup[s])==index[s]["fingerprint"],"Supabase version changed")
    print("PASS: certified catalog fingerprints and encrypted copies; no repeated cloud downloads",flush=True)
def app_ticket(eid,size,mime,token,cookie):
    url=APP+"/api/innova-storage/authorize/"+eid
    data=json_request(url,{"Authorization":"Bearer "+token,"Cookie":cookie},"POST")
    media=data.get("url","")
    require(re.fullmatch(re.escape(PUBLIC+"/v1/evidences/"+eid+"/media/")+r"[A-Za-z0-9_-]{43}",media) and data.get("expires_in")==300 and data.get("size_bytes")==size and data.get("mime_type")==mime,"Production route did not return expected Dell ticket")
    range_read(media,size)
    return media
def anonymous_app_check(eid):
    url=APP+"/api/innova-storage/authorize/"+eid
    try:
        with open_request(url,method="POST") as res:got=res.status;location=res.headers.get("Location","")
    except urllib.error.HTTPError as e:
        got=e.code;location=e.headers.get("Location","");e.close()
    # Next.js proxy redirects a cookie-less session to login before the handler.
    require(got==401 or (got==307 and urllib.parse.urljoin(APP,location)==APP+"/login"),"Unexpected anonymous response: HTTP "+str(got))
def archive_check(c,index):
    h={"apikey":c["secret_key"]}
    rows=json_request(table_url("portfolio_archive_items",{"source_table":"eq.evidences","source_id":"in.("+",".join(index)+")","select":"source_id,owner_id,source_deleted,snapshot","limit":"10"}),h)
    require(len(rows)==9 and {r["source_id"] for r in rows}==set(index),"Archive scope changed")
    for row in rows:
        r=index[row["source_id"]];s=row["snapshot"]
        require(row["owner_id"]==r["created_by"] and row["source_deleted"] is False and s.get("file_url")==r["legacy_url"] and s.get("file_size")==r["size_bytes"] and s.get("file_type")==r["mime_type"],"Archived metadata changed")
def main():
    require(os.geteuid()==0 and sys.stdin.isatty() and sys.argv[1:]==["--eliminar"],"Use sudo and --eliminar")
    require(len(ROWS)==9 and len({r[0] for r in ROWS})==9 and len({r[1] for r in ROWS})==9 and sum(r[2] for r in ROWS)==TOTAL,"Wrong fixed scope")
    require(os.path.ismount("/mnt/intranet-backup-disk"),"Dell disk unavailable")
    trusted(ROOT)
    for name,digest in [("local_pilot_runtime.py",EXPECTED_RUNTIME),("local_read_auth.py",EXPECTED_AUTH)]:
        p=ROOT/name;trusted(p);require(hashlib.sha256(p.read_bytes()).hexdigest()==digest,"Installed reader changed")
    bp=pathlib.Path("/usr/local/lib/crealab-backup/backup.py");trusted(bp)
    spec=importlib.util.spec_from_file_location("crealab_backup",bp)
    b=importlib.util.module_from_spec(spec);spec.loader.exec_module(b)
    require(b.REF=="xfleqorozycfdmefdejs" and b.BASE==BASE and b.R2BUCKET=="innova-crealab" and b.MOUNT.is_mount(),"Wrong backup project")
    require(pathlib.Path(b.DEST)==b.MOUNT/"CREALAB_BACKUP","Wrong backup root")
    c=config()
    # Test production with three ordinary temporary authenticated sessions;
    # at most three tickets per session (existing per-session limit is four).
    email=input("Correo administrador CreaLab: ").strip()
    password=getpass.getpass("Contraseña CreaLab (no visible): ")
    with open("/run/lock/crealab-quota-read-scope.lock","a") as scope_lock:
      fcntl.flock(scope_lock,fcntl.LOCK_EX)
      with (b.STATE/"objects.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        index=registry(c)
        require(all(r["enabled"] is True for r in index.values()),"Nine registry flags not active")
        archive_check(c,index)
        _,sup=b.sup_inventory();r2=b.r2_inventory()
        verify_copies(b,sup,r2)
        present=[key for _,key,_,_ in ROWS if ("supabase","evidencias",key) in sup]
        for eid,_,_,_ in ROWS:
            anonymous_app_check(eid)
        print("PASS: production routes enabled; anonymous access denied 9/9",flush=True)
        token=None
        try:
            for offset in range(0,9,3):
                if token:logout(c,token);token=None
                token,cookie=login(c,email,password)
                user_precheck(c,token,index)
                for i,(eid,key,size,sha) in enumerate(ROWS[offset:offset+3],offset+1):
                    last_media=app_ticket(eid,size,index[eid]["mime_type"],token,cookie)
                    last_size=size
                    print(f"PASS production {i}/9: authorized Dell ticket + HTTPS 206",flush=True)
            del email,password
            # No flag changes or evidence updates. Verify only fixed references.
            live=registry(c)
            require(live==index,"Registry changed; no deletion")
            archive_check(c,index);user_precheck(c,token,index)
            _,latest=b.sup_inventory();latest_r2=b.r2_inventory()
            for _,key,_,_ in ROWS:
                s=("supabase","evidencias",key);r=("r2",b.R2BUCKET,"evidencias/"+key)
                require((s in latest)==(s in sup) and (s not in sup or b.fp(latest[s])==b.fp(sup[s])) and r in latest_r2 and b.fp(latest_r2[r])==b.fp(r2[r]),"Cloud object version changed; no deletion")
            before=sum(x["size"] for x in latest.values())
            if present:
                print("PASS pre-delete: "+str(len(present))+" fixed objects; "+str(sum(row[2] for row in ROWS if row[1] in present))+" bytes",flush=True)
                req=urllib.request.Request(BASE+"/storage/v1/object/evidencias",data=json.dumps({"prefixes":present}).encode(),headers=b.sup_headers(),method="DELETE")
                try:
                    with b.OPENER.open(req,timeout=120) as response:print("Storage API HTTP",response.status,flush=True)
                except Exception:print("AVISO: respuesta de Storage incierta; verificar inventario sin reintentar",flush=True)
            _,after=b.sup_inventory();after_r2=b.r2_inventory()
            removed=[key for key in present if ("supabase","evidencias",key) not in after]
            freed=sum(row[2] for row in ROWS if row[1] in removed)
            print(f"RESULTADO: {len(removed)}/{len(present)} retirados; {freed} bytes liberados; CreaLab antes {before}, después {sum(x['size'] for x in after.values())} bytes.",flush=True)
            require(all(("supabase","evidencias",key) not in after for _,key,_,_ in ROWS),"Incomplete deletion; inspect before retry")
            require(all(("r2",b.R2BUCKET,"evidencias/"+key) in after_r2 and b.fp(after_r2[("r2",b.R2BUCKET,"evidencias/"+key)])==b.fp(r2[("r2",b.R2BUCKET,"evidencias/"+key)]) for _,key,_,_ in ROWS),"R2 changed; inspect immediately")
            require(registry(c)==index,"Registry changed after removal")
            archive_check(c,index)
            # Fresh fourth ticket in the last session, not a cached legacy URL.
            eid,_,size,_=ROWS[-1];app_ticket(eid,size,index[eid]["mime_type"],token,cookie)
            print("PASS: 9 originals absent from Supabase, R2 and Dell preserved, production reader working after removal.",flush=True)
        finally:
            if token:logout(c,token)
if __name__=="__main__":
    try:main()
    except KeyboardInterrupt:print("FAIL: interrupted; inspect inventory before retry",file=sys.stderr);sys.exit(1)
    except urllib.error.HTTPError as e:print("FAIL: HTTP "+str(e.code)+(" (session redirect; production proxy denied access)" if e.code==307 else ""),file=sys.stderr);sys.exit(1)
    except Exception as e:print("FAIL: "+(str(e) if isinstance(e,RuntimeError) else type(e).__name__),file=sys.stderr);sys.exit(1)
