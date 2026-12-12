#!/usr/bin/env python3
"""Read-only quota audit for precisely nine existing evidence objects.
Reuse installed backup helpers. No deletes, no flag changes, no production publication.
"""
import fcntl, importlib.util, json, os, pathlib, subprocess, sys, tempfile

ITEMS = [
  [
    "d26fe332-2d4c-4ac1-947f-8bb5d2942a25/1788963210837.mp4",
    51317925,
    "eca574a2c8c78d311cc49c8ffee83e34984df779c53f46adce2668d4e9c72aac"
  ],
  [
    "d26fe332-2d4c-4ac1-947f-8bb5d2942a25/1788360067536.mp4",
    43093640,
    "ca0f1278076bc7f704579ca4443ebfb6a58a04389abf4a94059a7c657d2ed3e3"
  ],
  [
    "0177fa7c-32e8-4aae-b341-af3c001e8a62/1788397648855.mov",
    32092262,
    "b810839236666fa8cc2b5f204b313538c8de7067aa0bff193a49f66cb8af5ca6"
  ],
  [
    "0177fa7c-32e8-4aae-b341-af3c001e8a62/1788397709951.mov",
    29782076,
    "fee02229f477c6abeb333116d1544c4e7bf7bb1da8526f6427933ee97692fc58"
  ],
  [
    "d26fe332-2d4c-4ac1-947f-8bb5d2942a25/1788962507051.mp4",
    21983538,
    "ee9976f61bf49e13a4d345a5dd3c4c963384e42033092442de56cdc452b3efb5"
  ],
  [
    "0177fa7c-32e8-4aae-b341-af3c001e8a62/1787755947275.mov",
    18607106,
    "fccb9815e2b630a056dbe0acdca9ddd255106205e7cfd1c7673addd32139bc16"
  ],
  [
    "4ab06137-29ab-4178-9be1-c4ae4068edfb/1788527522086.mp4",
    15083395,
    "d16ab41d679763018e1439f0530b553c4a6bba9814f9d20416ba27de6929af89"
  ],
  [
    "4ab06137-29ab-4178-9be1-c4ae4068edfb/1787930944572.mp4",
    12387460,
    "37b52d918786b3ece8db8289ede45407c7ade7303c24531b8d43ff6e12a24e32"
  ],
  [
    "0177fa7c-32e8-4aae-b341-af3c001e8a62/1788397919323.mov",
    12313151,
    "eba592f24ac1378f0b2119789f914e9b20a82b143a99acd9fe651b7080da251f"
  ]
]
TOTAL = 236660553

def require(value, label):
    if not value:
        raise RuntimeError(label)

def read_manifest(b, root, directory):
    require(root.is_dir() and not root.is_symlink(), "Invalid storage root")
    require((root/directory).is_dir() and not (root/directory).is_symlink(), "Invalid catalog directory")
    files=sorted(p for p in (root/directory).glob("*.json.gpg") if p.is_file() and not p.is_symlink())
    require(bool(files), "No encrypted manifest")
    data=json.loads(subprocess.check_output(b.GPG+["--decrypt",str(files[-1])],stderr=subprocess.DEVNULL))
    require(data.get("project")==b.REF, "Wrong project")
    return {(r["source"],r["bucket"],r["path"]):r for r in data["objects"]}

def main():
    require(len(sys.argv)==1 and os.geteuid()==0,"sudo; no arguments")
    require(len(ITEMS)==9 and len({i[0] for i in ITEMS})==9 and sum(i[1] for i in ITEMS)==TOTAL,"Unexpected fixed scope")
    spec=importlib.util.spec_from_file_location("crealab_backup","/usr/local/lib/crealab-backup/backup.py")
    b=importlib.util.module_from_spec(spec);spec.loader.exec_module(b)
    require(b.REF=="xfleqorozycfdmefdejs" and b.R2BUCKET=="innova-crealab" and b.MOUNT.is_mount(),"Wrong project or disk")
    active=b.MOUNT/"CREALAB_STORAGE"
    history=b.MOUNT/"CREALAB_BACKUP"
    require(pathlib.Path(b.DEST)==history,"Unexpected backup root")
    with (b.STATE/"objects.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        manifests=[(active,read_manifest(b,active,"catalogs")),(history,read_manifest(b,history,"snapshots"))]
        _,sup=b.sup_inventory();r2=b.r2_inventory()
        with tempfile.TemporaryDirectory(dir=b.STATE) as work:
            for i,(key,size,sha) in enumerate(ITEMS,1):
                s=("supabase","evidencias",key); r=("r2",b.R2BUCKET,"evidencias/"+key)
                require(s in sup and r in r2,f"Object {i}: missing cloud copy")
                for root,records in manifests:
                    require(s in records and r in records,f"Object {i}: missing catalog entry")
                    for k,inventory in [(s,sup),(r,r2)]:
                        rec=records[k]
                        require(rec["size"]==size and inventory[k]["size"]==size and rec["sha256"]==sha and rec["fingerprint"]==b.fp(inventory[k]),f"Object {i}: catalog/version mismatch")
                        obj=root/"objects"/(sha+".gpg")
                        require(not (root/"objects").is_symlink() and obj.is_file() and not obj.is_symlink() and b.digest(obj)==rec["encrypted_sha256"] and b.decrypt_digest(obj)==sha,f"Object {i}: encrypted/plaintext integrity failure")
                for k in (s,r):
                    tmp=pathlib.Path(work)/"object"
                    b.download(k,tmp)
                    require(tmp.stat().st_size==size and b.digest(tmp)==sha,f"Object {i}: cloud bytes mismatch")
                    tmp.unlink()
                print(f"PASS object {i}/9: {size} bytes, registry SHA256 + Dell active + Dell history + Supabase + R2",flush=True)
        _,latest=b.sup_inventory();latest_r2=b.r2_inventory()
        for key,size,sha in ITEMS:
            s=("supabase","evidencias",key);r=("r2",b.R2BUCKET,"evidencias/"+key)
            require(s in latest and r in latest_r2 and b.fp(latest[s])==b.fp(sup[s]) and b.fp(latest_r2[r])==b.fp(r2[r]),"Cloud version changed; rerun audit")
    print(f"PASS: 9 objects, {TOTAL} bytes verified. READ ONLY. Provider activation and authorized application tests still required before deletion.",flush=True)

if __name__=="__main__":
    try:main()
    except Exception as e:
        print("FAIL:",str(e) if isinstance(e,RuntimeError) else type(e).__name__,file=sys.stderr)
        sys.exit(1)
