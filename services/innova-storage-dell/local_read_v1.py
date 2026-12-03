"""Staged local-v1 read authorization. No service startup or production activation.
Only the broker may use this module. The caller must supply a real consent
verification callback; absence or a non-True result denies access.
"""
import re
from local_read_auth import Denied, JWT, one, request_json
from local_catalog import sha_ok

PREFIX='/api/innova-storage/dell/evidence/'
UUID=re.compile(r'[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}')
from local_capacity import LIMIT
MAX=LIMIT

def valid_id(value):
    return isinstance(value,str) and UUID.fullmatch(value) is not None

def authorize_v1(evidence_id,token,public_key,secret_key,consent,fetch=request_json):
    if not valid_id(evidence_id):raise Denied(404)
    if not isinstance(token,str) or not 20<=len(token)<=8192 or not JWT.fullmatch(token):
        raise Denied(401)
    if not public_key.startswith('sb_publishable_') or not secret_key.startswith('sb_secret_'):
        raise Denied(503)
    user_headers={'apikey':public_key,'Authorization':'Bearer '+token,'Accept':'application/json'}
    user=fetch('/auth/v1/user',user_headers)
    uid=user.get('id') if isinstance(user,dict) else None
    if not valid_id(uid):raise Denied(401)
    profile=one(fetch('/rest/v1/profiles',user_headers,{'id':'eq.'+uid,'select':'role,blocked','limit':'1'}),403)
    if profile.get('blocked') is not False:raise Denied(403)
    # Must be implemented by trusted institutional authorization before deployment.
    try:
        allowed=consent(user,token)
    except Exception:
        raise Denied(503) from None
    if allowed is not True:raise Denied(403)
    row=one(fetch('/rest/v1/evidences',user_headers,{'id':'eq.'+evidence_id,
        'select':'id,project_id,created_by,file_url,file_name,file_size,file_type','limit':'1'}))
    if row.get('id')!=evidence_id or not valid_id(row.get('project_id')) or not valid_id(row.get('created_by')):
        raise Denied(404)
    if row['created_by']!=uid and profile.get('role') not in ('admin','administrador'):
        raise Denied(404)
    prefix=PREFIX+evidence_id+'/'
    url=row.get('file_url')
    if not isinstance(url,str) or not url.startswith(prefix):raise Denied(404)
    upload_id=url[len(prefix):]
    if not valid_id(upload_id):raise Denied(404)
    # Only after user-scoped RLS and authorization, consult private immutable ledger.
    # The service key is never sent to the browser or mixed with the caller JWT.
    entry=one(fetch('/rest/v1/innova_dell_evidence_uploads',
        {'apikey':secret_key,'Accept':'application/json'},
        {'upload_id':'eq.'+upload_id,'select':'upload_id,evidence_id,project_id,actor_id,filename,mime_type,size_bytes,sha256,encrypted_sha256','limit':'1'}))
    checks={'upload_id':upload_id,'evidence_id':evidence_id,'project_id':row['project_id'],
        'actor_id':row['created_by'],'filename':row.get('file_name'),'mime_type':row.get('file_type'),'size_bytes':row.get('file_size')}
    if any(entry.get(k)!=v for k,v in checks.items()):raise Denied(404)
    size=entry.get('size_bytes');mime=entry.get('mime_type');name=entry.get('filename')
    if type(size) is not int or not 0<size<=MAX or type(row.get('file_size')) is not int:
        raise Denied(404)
    if not isinstance(name,str) or not 1<=len(name)<=255 or '/' in name or '\\' in name or any(ord(c)<32 or ord(c)==127 for c in name):
        raise Denied(404)
    if not isinstance(mime,str) or len(mime)>128 or not re.fullmatch(r'[A-Za-z0-9.+-]+/[A-Za-z0-9.+-]+',mime):
        raise Denied(404)
    if not sha_ok(entry.get('sha256')) or not sha_ok(entry.get('encrypted_sha256')):raise Denied(404)
    return {'upload_id':upload_id,'resource_id':evidence_id,'actor_id':row['created_by'],
        'project_id':row['project_id'],'bucket':'evidencias','size':size,'mime':mime,
        'filename':name,'sha256':entry['sha256'],'encrypted_sha256':entry['encrypted_sha256']}

def read_v1(ref,store):
    """Reference must come exclusively from authorize_v1, never an HTTP body."""
    return store.get(ref['upload_id'],ref['actor_id'],ref['resource_id'],ref['bucket'],ref['sha256'],
        expected_meta={k:ref[k] for k in ('size','mime','filename','encrypted_sha256')})
