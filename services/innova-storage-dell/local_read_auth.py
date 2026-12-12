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
# Exact, independently audited quota group; old pilot authorization is unchanged.
QUOTA_NINE={
    '6eaf54f1-25b7-4be9-a7ac-d3e9db241a1a': ('d26fe332-2d4c-4ac1-947f-8bb5d2942a25/1788963210837.mp4', 51317925, 'eca574a2c8c78d311cc49c8ffee83e34984df779c53f46adce2668d4e9c72aac'),
    '78570e09-2a95-47a7-844e-45ae6b2ed224': ('d26fe332-2d4c-4ac1-947f-8bb5d2942a25/1788360067536.mp4', 43093640, 'ca0f1278076bc7f704579ca4443ebfb6a58a04389abf4a94059a7c657d2ed3e3'),
    'ffd596aa-a7af-4aa4-a335-577388e54661': ('0177fa7c-32e8-4aae-b341-af3c001e8a62/1788397648855.mov', 32092262, 'b810839236666fa8cc2b5f204b313538c8de7067aa0bff193a49f66cb8af5ca6'),
    'dd945382-7d6f-4a03-af86-90363a507d93': ('0177fa7c-32e8-4aae-b341-af3c001e8a62/1788397709951.mov', 29782076, 'fee02229f477c6abeb333116d1544c4e7bf7bb1da8526f6427933ee97692fc58'),
    'f881bf71-2eb4-4adc-9758-de17edb2e8b9': ('d26fe332-2d4c-4ac1-947f-8bb5d2942a25/1788962507051.mp4', 21983538, 'ee9976f61bf49e13a4d345a5dd3c4c963384e42033092442de56cdc452b3efb5'),
    '868b1428-0978-4dc9-ab32-af899f55570a': ('0177fa7c-32e8-4aae-b341-af3c001e8a62/1787755947275.mov', 18607106, 'fccb9815e2b630a056dbe0acdca9ddd255106205e7cfd1c7673addd32139bc16'),
    'a30f2f96-5db1-4ee3-bce7-f31315812643': ('4ab06137-29ab-4178-9be1-c4ae4068edfb/1788527522086.mp4', 15083395, 'd16ab41d679763018e1439f0530b553c4a6bba9814f9d20416ba27de6929af89'),
    '468c2b98-90da-4bfe-981e-39fda95fd803': ('4ab06137-29ab-4178-9be1-c4ae4068edfb/1787930944572.mp4', 12387460, '37b52d918786b3ece8db8289ede45407c7ade7303c24531b8d43ff6e12a24e32'),
    'd3b19b72-24db-41a0-a668-4d4c5f93b8fa': ('0177fa7c-32e8-4aae-b341-af3c001e8a62/1788397919323.mov', 12313151, 'eba592f24ac1378f0b2119789f914e9b20a82b143a99acd9fe651b7080da251f'),
}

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
    visible=fetch('/rest/v1/evidences',headers,{'id':'eq.'+evidence_id,'select':'id,project_id,created_by,file_url,file_size,file_type','limit':'1'})
    quota=evidence_id in QUOTA_NINE
    admin=profile.get('role') in ('admin','administrador')
    if not isinstance(visible,list) or len(visible)>1:raise Denied(404)
    row=visible[0] if visible else None
    if not quota:
        # The previous five pilot IDs retain author/admin + RLS.
        if not row or row.get('id')!=evidence_id or (row.get('created_by')!=uid and not admin):raise Denied(404)
    secret_headers={'apikey':secret_key,'Accept':'application/json'}
    registry=one(fetch('/rest/v1/innova_r2_evidence_registry',secret_headers,
        {'evidence_id':'eq.'+evidence_id,'select':'evidence_id,project_id,created_by,legacy_url,source_key,sha256,size_bytes,mime_type,enabled','limit':'1'}))
    checks=(('id','evidence_id'),('project_id','project_id'),('created_by','created_by'),('file_url','legacy_url'),('file_size','size_bytes'),('file_type','mime_type'))
    if registry.get('enabled') is not True or registry.get('evidence_id')!=evidence_id:raise Denied(404)
    if quota and (registry.get('source_key'),registry.get('size_bytes'),registry.get('sha256'))!=QUOTA_NINE[evidence_id]:raise Denied(404)
    live=bool(row and all(row.get(a)==registry.get(b) for a,b in checks))
    if not live:
        # Historical access only for the recorded owner/admin, matching the private
        # archive and immutable original metadata, never a caller-supplied file path.
        if not quota or (uid!=registry.get('created_by') and not admin):raise Denied(404)
        archive=one(fetch('/rest/v1/portfolio_archive_items',secret_headers if admin else headers,
            {'source_table':'eq.evidences','source_id':'eq.'+evidence_id,'owner_id':'eq.'+registry['created_by'],
             'select':'source_table,source_id,owner_id,snapshot','limit':'2'}))
        snapshot=archive.get('snapshot')
        if archive.get('source_table')!='evidences' or archive.get('source_id')!=evidence_id or archive.get('owner_id')!=registry.get('created_by') or not isinstance(snapshot,dict):raise Denied(404)
        # The existing archive trigger keeps one latest snapshot, so a later
        # replacement may update its URL. The original is pinned by the nine
        # audited key/size/hash tuples and the service-only registry; only the
        # original archive owner or admin may recover it.
        if snapshot.get('file_url')==registry.get('legacy_url'):
            if any(snapshot.get(a)!=registry.get(b) for a,b in (('file_size','size_bytes'),('file_type','mime_type'))):raise Denied(404)
        elif not isinstance(snapshot.get('file_url'),str) or not snapshot['file_url']:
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
