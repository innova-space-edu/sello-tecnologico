"""Authenticated CreaLab disk reads. Supabase is metadata/auth only.
No signing of R2 URLs, no Storage request, no arbitrary file path from clients.
"""
import json
import re
import urllib.parse
import urllib.request
import urllib.error
from local_catalog import safe_key,sha_ok,PROJECT
BASE='https://'+PROJECT+'.supabase.co'
UUID=re.compile(r'[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}',re.I)
JWT=re.compile(r'[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+')
MAX=100_000_000

class Denied(Exception):
    def __init__(self,status):
        self.status=status
        super().__init__('HTTP '+str(status))

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None

def request_json(path,headers,query=None):
    if not path.startswith(('/auth/v1/user','/rest/v1/')):
        raise ValueError('invalid API path')
    url=BASE+path+('?' + urllib.parse.urlencode(query) if query else '')
    opener=urllib.request.build_opener(NoRedirect())
    try:
        with opener.open(urllib.request.Request(url,headers=headers),timeout=8) as r:
            raw=r.read(65537)
            if len(raw)>65536: raise Denied(503)
            return json.loads(raw)
    except urllib.error.HTTPError as e:
        raise Denied(401 if e.code==401 else 403 if e.code==403 else 503) from None
    except (OSError,ValueError):
        raise Denied(503) from None

def one(value,status=404):
    if not isinstance(value,list) or len(value)!=1 or not isinstance(value[0],dict):
        raise Denied(status)
    return value[0]

def authorize(evidence_id,token,public_key,secret_key,fetch=request_json):
    if not isinstance(evidence_id,str) or not UUID.fullmatch(evidence_id):
        raise Denied(404)
    if not isinstance(token,str) or not 20<=len(token)<=8192 or not JWT.fullmatch(token):
        raise Denied(401)
    if not public_key.startswith('sb_publishable_') or not secret_key.startswith('sb_secret_'):
        raise Denied(503)
    headers={'apikey':public_key,'Authorization':'Bearer '+token,'Accept':'application/json'}
    user=fetch('/auth/v1/user',headers)
    uid=user.get('id','') if isinstance(user,dict) else ''
    if not isinstance(uid,str) or not UUID.fullmatch(uid):
        raise Denied(401)
    profile=one(fetch('/rest/v1/profiles',headers,{'id':'eq.'+uid,'select':'role,blocked','limit':'1'}),403)
    if profile.get('blocked') is not False: raise Denied(403)
    row=one(fetch('/rest/v1/evidences',headers,{'id':'eq.'+evidence_id,'select':'id,project_id,created_by,file_url,file_size,file_type','limit':'1'}))
    # Preserve pilot authorization: owner or administrator, AND user-scoped RLS.
    if row.get('id')!=evidence_id or (row.get('created_by')!=uid and profile.get('role') not in ('admin','administrador')):
        raise Denied(404)
    registry=one(fetch('/rest/v1/innova_r2_evidence_registry',{'apikey':secret_key,'Accept':'application/json'},
        {'evidence_id':'eq.'+evidence_id,'select':'evidence_id,project_id,created_by,legacy_url,source_key,sha256,size_bytes,mime_type,enabled','limit':'1'}))
    checks=(('id','evidence_id'),('project_id','project_id'),('created_by','created_by'),('file_url','legacy_url'),('file_size','size_bytes'),('file_type','mime_type'))
    if registry.get('enabled') is not True or any(row.get(a)!=registry.get(b) for a,b in checks):
        raise Denied(404)
    size=registry.get('size_bytes')
    mime=registry.get('mime_type')
    if type(size) is not int or not 0<size<=MAX or not sha_ok(registry.get('sha256')) or not isinstance(mime,str) or len(mime)>128:
        raise Denied(404)
    try: key=safe_key(registry.get('source_key'))
    except ValueError: raise Denied(404) from None
    # Registry is a trusted mapping; file_url is checked only for equality, never fetched.
    return {'bucket':'evidencias','key':key,'sha256':registry['sha256'],'size':size,'mime':mime}

def media_type(mime):
    # HTML/SVG and unknown types must download as bytes rather than execute in the browser.
    return mime if mime in ('video/mp4','video/quicktime','video/webm','image/jpeg','image/png','image/webp','image/gif','application/pdf','audio/mpeg','audio/wav') else 'application/octet-stream'
