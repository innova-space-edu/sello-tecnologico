#!/usr/bin/env python3
"""Read-only audit of registered evidence references against the encrypted Dell catalog.
Supabase metadata only; never reads cloud file bytes, prints personal data or changes flags.
"""
import collections
import os
import sys
from urllib.parse import urlsplit,unquote
from local_catalog import ACTIVE,load_active,resolve,decrypt_bounded,safe_key,sha_ok
from local_read_auth import BASE,UUID,request_json
from local_pilot_runtime import load_config
LIMIT=100_000_000

def pages(table,fields,headers,fetch=request_json):
    for offset in range(0,20000,25):
        rows=fetch('/rest/v1/'+table,headers,{'select':fields,'order':('evidence_id' if table=='innova_r2_evidence_registry' else 'id')+'.asc','limit':'25','offset':str(offset)})
        if not isinstance(rows,list) or len(rows)>25:raise RuntimeError('unexpected metadata page')
        yield from rows
        if len(rows)<25:return
    raise RuntimeError('inventory exceeds audit bound')

def validate(row,reg,index):
    if not reg:return 'unregistered',None
    checks=(('id','evidence_id'),('project_id','project_id'),('created_by','created_by'),('file_url','legacy_url'),('file_size','size_bytes'),('file_type','mime_type'))
    if any(row.get(a)!=reg.get(b) for a,b in checks):return 'metadata_mismatch',None
    if not isinstance(row.get('id'),str) or not UUID.fullmatch(row['id']):return 'metadata_mismatch',None
    try:
        key=safe_key(reg.get('source_key'))
        url=urlsplit(row['file_url'])
        prefix='/storage/v1/object/public/evidencias/'
        if url.scheme!='https' or url.netloc!=urlsplit(BASE).netloc or url.query or url.fragment or not url.path.startswith(prefix) or unquote(url.path[len(prefix):])!=key:
            return 'legacy_url_mismatch',None
    except (ValueError,TypeError):return 'legacy_url_mismatch',None
    size=reg.get('size_bytes');sha=reg.get('sha256')
    if type(size) is not int or not 0<size<=LIMIT or not sha_ok(sha):return 'invalid_file_metadata',None
    match=index.get(('evidencias',key))
    if not match or match[:2]!=(sha,size):return 'catalog_mismatch',None
    return 'matched',(key,sha,size,match[2])

def audit_rows(evidences,registry,index,verify):
    regs={}
    for r in registry:
        eid=r.get('evidence_id')
        if eid in regs:raise RuntimeError('duplicate registry record')
        regs[eid]=r
    seen=set();done=set();counts=collections.Counter();unique_bytes=0
    for row in evidences:
        eid=row.get('id')
        if eid in seen:raise RuntimeError('duplicate evidence record')
        seen.add(eid)
        if not row.get('file_url'):continue
        counts['evidence_files']+=1
        reg=regs.get(eid)
        if reg and reg.get('enabled') is True:counts['enabled']+=1
        status,ref=validate(row,reg,index)
        counts[status]+=1
        if ref is None:continue
        key,sha,size,cipher=ref
        object_id=(sha,size,cipher)
        if object_id not in done:
            try:verify(key,sha,size)
            except Exception:
                counts['integrity_failed']+=1;continue
            done.add(object_id);unique_bytes+=size
        counts['verified']+=1
    counts['orphan_registry']=len(set(regs)-seen)
    counts['unique_verified']=len(done)
    counts['unique_bytes_verified']=unique_bytes
    return dict(counts)

def main():
    if os.geteuid()!=0:raise RuntimeError('sudo required')
    config=load_config()
    headers={'apikey':config['secret_key'],'Accept':'application/json'}
    fields='id,project_id,created_by,file_url,file_size,file_type'
    regfields='evidence_id,project_id,created_by,legacy_url,source_key,sha256,size_bytes,mime_type,enabled'
    # Read twice to reject observed concurrent metadata changes during the audit.
    before=list(pages('evidences',fields,headers));registry=list(pages('innova_r2_evidence_registry',regfields,headers))
    index,b=load_active()
    def verify(key,sha,size):
        data=resolve(index,'evidencias',key,sha,size,ACTIVE/'objects',b.digest,lambda p,n:decrypt_bounded(b.GPG,p,n))
        del data
    result=audit_rows(before,registry,index,verify)
    if before!=list(pages('evidences',fields,headers)) or registry!=list(pages('innova_r2_evidence_registry',regfields,headers)):
        raise RuntimeError('metadata changed during audit; rerun')
    for key,value in sorted(result.items()):print(f'{key}={value}',flush=True)
    if not result.get('evidence_files') or result.get('verified',0)!=result['evidence_files'] or result.get('orphan_registry',0):
        raise RuntimeError('inventory incomplete; do not switch provider')
    print('PASS: registered evidence metadata and actual Dell plaintext SHA256 verified; read-only',flush=True)
if __name__=='__main__':
    try:main()
    except Exception as e:
        print('FAIL: '+type(e).__name__,file=sys.stderr);sys.exit(1)
