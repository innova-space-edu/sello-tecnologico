#!/usr/bin/env python3
"""Certify the nine staged evidence IDs through the installed reader.
Real admin session; temporary exact registry activation; restore flags on exit.
No Supabase Storage or R2 bytes, no original deletion, no credential persistence.
"""
import ast, fcntl, getpass, hashlib, json, os, pathlib, re, signal, stat, sys, urllib.request, urllib.parse, urllib.error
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
def login(c):
    email=input("Correo de administrador CreaLab: ").strip()
    password=getpass.getpass("Contraseña de CreaLab (no visible): ")
    try:
        data=json_request(BASE+"/auth/v1/token?grant_type=password",{"apikey":c["public_key"]},"POST",{"email":email,"password":password})
        token=data.get("access_token","")
        require(re.fullmatch(r"[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+",token) and len(token)<=8192,"Invalid session")
        return token
    finally:del password,email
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
def change(c,enabled):
    # Conditional update restricted to the nine fixed evidence IDs.
    headers={"apikey":c["secret_key"],"Prefer":"return=representation"}
    rows=json_request(registry_url(not enabled),headers,"PATCH",{"enabled":enabled})
    require(isinstance(rows,list) and len(rows)==9 and {r["evidence_id"] for r in rows}=={r[0] for r in ROWS},"Registry update count mismatch")
    require(all(r["enabled"] is enabled for r in registry(c).values()),"Registry flag verification failed")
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
def full_read(eid,size,sha,token):
    url=LOCAL+"/v1/evidences/"+eid+"/content"
    h={"Authorization":"Bearer "+token}
    with open_request(url,h,timeout=90) as res:
        require(res.status==200 and int(res.headers["Content-Length"])==size,"Full read length/status mismatch")
        digest=hashlib.sha256();n=0
        while True:
            data=res.read(1024*1024)
            if not data:break
            n+=len(data);require(n<=size,"Unexpected extra bytes");digest.update(data)
        require(n==size and digest.hexdigest()==sha,"Gateway plaintext SHA256 mismatch")
    return n
def range_read(url,size,token=None):
    h={"Range":"bytes=0-15"}
    if token:h["Authorization"]="Bearer "+token
    with open_request(url,h,timeout=90) as res:
        require(res.status==206 and res.headers.get("Content-Range")==f"bytes 0-15/{size}" and len(res.read(17))==16,"Range response mismatch")
def test_ticket(eid,size,token):
    base=PUBLIC+"/v1/evidences/"+eid
    data=json_request(base+"/ticket",{"Authorization":"Bearer "+token},"POST")
    path=data.get("path","")
    require(re.fullmatch(re.escape("/v1/evidences/"+eid+"/media/")+r"[A-Za-z0-9_-]{43}",path) and data.get("expires_in")==300 and data.get("size_bytes")==size,"Invalid public gateway ticket")
    range_read(PUBLIC+path,size)
    print("PASS: public HTTPS ticket and media range",flush=True)
def interrupt(*_):raise KeyboardInterrupt()
def main():
    require(os.geteuid()==0 and sys.stdin.isatty() and len(sys.argv)==1,"Run interactively with sudo; no arguments")
    require(len(ROWS)==9 and sum(r[2] for r in ROWS)==TOTAL,"Wrong scope")
    require(os.path.ismount("/mnt/intranet-backup-disk"),"Dell disk unavailable")
    runtime=ROOT/"local_pilot_runtime.py";trusted(ROOT);trusted(runtime)
    require(hashlib.sha256(runtime.read_bytes()).hexdigest()==EXPECTED_RUNTIME,"Runtime changed; revalidate scope")
    for sig in (signal.SIGINT,signal.SIGTERM,signal.SIGHUP):signal.signal(sig,interrupt)
    with open("/run/lock/crealab-quota-read-scope.lock","a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        c=config();index=registry(c)
        require(all(r["enabled"] is False for r in index.values()),"Expected nine disabled rows; do not proceed")
        for eid,_,_,_ in ROWS:
            expect_status(LOCAL+"/v1/evidences/"+eid+"/content",401)
        token=login(c)
        armed=False
        try:
            user_precheck(c,token,index)
            # First prove disabled references cannot be used with a genuine admin session.
            expect_status(LOCAL+"/v1/evidences/"+ROWS[0][0]+"/content",404,{"Authorization":"Bearer "+token})
            armed=True
            change(c,True)
            print("PASS: exact nine references temporarily enabled",flush=True)
            verified=0
            for i,(eid,key,size,sha) in enumerate(ROWS,1):
                verified+=full_read(eid,size,sha,token)
                range_read(PUBLIC+"/v1/evidences/"+eid+"/content",size,token)
                print(f"PASS {i}/9: {size} bytes, actual Dell SHA256, public HTTPS 206",flush=True)
            test_ticket(ROWS[0][0],ROWS[0][2],token)
            require(verified==TOTAL,"Unexpected byte total")
        finally:
            try:
                if armed:
                    # Restore only rows now enabled; handle a partial/ambiguous PATCH.
                    live=registry(c)
                    if any(r["enabled"] for r in live.values()):
                        headers={"apikey":c["secret_key"],"Prefer":"return=representation"}
                        json_request(registry_url(True),headers,"PATCH",{"enabled":False})
                    require(all(r["enabled"] is False for r in registry(c).values()),"RESTORE FAILED: verify nine registry flags immediately")
                    print("PASS: nine registry flags restored to disabled",flush=True)
            finally:logout(c,token)
        print(f"PASS: 9/9 authorized gateway reads, {TOTAL} bytes, no Storage deletion. Application routing and role coverage still required.",flush=True)
if __name__=="__main__":
    try:main()
    except KeyboardInterrupt:print("FAIL: interrupted",file=sys.stderr);sys.exit(1)
    except urllib.error.HTTPError as e:print("FAIL: HTTP "+str(e.code),file=sys.stderr);sys.exit(1)
    except Exception as e:print("FAIL: "+(str(e) if isinstance(e,RuntimeError) else type(e).__name__),file=sys.stderr);sys.exit(1)
