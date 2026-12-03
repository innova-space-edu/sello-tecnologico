"""Verify short-lived, file-specific upload grants issued by the CreaLab web application.
A grant only authorizes storing immutable bytes; it never grants DB publication or read access.
"""
import base64
import binascii
import hashlib
import hmac
import json
import re
import time
from local_durable_store import check_id
from local_capacity import LIMIT
MAX=LIMIT
HEX=re.compile(r'[a-f0-9]{64}')
B64=re.compile(r'[A-Za-z0-9_-]+')
MIME=re.compile(r'[a-zA-Z0-9.+-]+/[a-zA-Z0-9.+-]+')
FIELDS={'v','aud','bucket','operation','actor_id','project_id','resource_id','upload_id','filename','mime','size','sha256','iat','exp'}
def decode(part):
    if not B64.fullmatch(part):raise ValueError('invalid encoding')
    raw=base64.b64decode(part+'='*(-len(part)%4),altchars=b'-_',validate=True)
    if base64.urlsafe_b64encode(raw).rstrip(b'=').decode()!=part:raise ValueError('noncanonical encoding')
    return raw
def unique_object(pairs):
    out={}
    for k,v in pairs:
        if k in out:raise ValueError('duplicate fields')
        out[k]=v
    return out
def verify_grant(grant,key_hex,now=None):
    if not isinstance(key_hex,str) or not HEX.fullmatch(key_hex):raise ValueError('invalid configuration')
    if not isinstance(grant,str) or not 50<=len(grant)<=4096:raise ValueError('invalid grant')
    try:
        payload,signature=grant.split('.')
        mac=decode(signature)
        expected=hmac.digest(bytes.fromhex(key_hex),b'crealab-upload-v1.'+payload.encode('ascii'),'sha256')
        if len(mac)!=32 or not hmac.compare_digest(mac,expected):raise ValueError('invalid signature')
        claims=json.loads(decode(payload),object_pairs_hook=unique_object)
    except (ValueError,UnicodeError,binascii.Error):raise ValueError('invalid grant') from None
    if not isinstance(claims,dict) or set(claims)!=FIELDS or type(claims['v']) is not int or claims['v']!=1 or claims['aud']!='crealab-dell-upload' or claims['bucket']!='evidencias' or claims['operation'] not in ('create','replace'):
        raise ValueError('invalid scope')
    for k in ('actor_id','project_id','resource_id','upload_id'):check_id(claims[k])
    name=claims['filename'];mime=claims['mime'];size=claims['size'];sha=claims['sha256']
    if not isinstance(name,str) or not 1<=len(name)<=255 or '/' in name or '\\' in name or any(ord(c)<32 or ord(c)==127 or 0xd800<=ord(c)<=0xdfff for c in name):
        raise ValueError('invalid filename')
    if not isinstance(mime,str) or len(mime)>128 or not MIME.fullmatch(mime) or type(size) is not int or not 1<=size<=MAX or not isinstance(sha,str) or not HEX.fullmatch(sha):
        raise ValueError('invalid metadata')
    now=int(time.time()) if now is None else now
    if type(claims['iat']) is not int or type(claims['exp']) is not int or claims['iat']<0 or claims['exp']-claims['iat']!=300 or claims['iat']>now+15 or claims['exp']<=now:
        raise ValueError('expired or invalid grant')
    return claims

def save_granted_upload(store,grant,key_hex,data,now=None):
    claims=verify_grant(grant,key_hex,now)
    if not isinstance(data,bytes) or len(data)!=claims['size'] or not hmac.compare_digest(hashlib.sha256(data).hexdigest(),claims['sha256']):
        raise ValueError('upload body does not match grant')
    return store.put(claims['upload_id'],claims['actor_id'],claims['resource_id'],claims['bucket'],claims['filename'],claims['mime'],data)
