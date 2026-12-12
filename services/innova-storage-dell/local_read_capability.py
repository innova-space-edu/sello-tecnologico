"""Staged signed read consent snapshot; no HTTP listener or production activation."""
import hmac,json,time
from local_upload_grant import decode,unique_object,HEX
from local_read_v1 import authorize_v1,valid_id
from local_read_auth import Denied,request_json
FIELDS={'v','aud','viewer_id','evidence_id','upload_id','iat','exp'}

def verify_read_grant(grant,key,now=None):
    if not isinstance(key,str) or not HEX.fullmatch(key):raise ValueError('configuration')
    if not isinstance(grant,str) or not 50<=len(grant)<=2048:raise ValueError('grant')
    try:
        payload,signature=grant.split('.')
        mac=decode(signature)
        expected=hmac.digest(bytes.fromhex(key),b'crealab-read-v1.'+payload.encode('ascii'),'sha256')
        if len(mac)!=32 or not hmac.compare_digest(mac,expected):raise ValueError('signature')
        claim=json.loads(decode(payload),object_pairs_hook=unique_object)
    except (ValueError,UnicodeError):raise ValueError('grant') from None
    if type(claim) is not dict or set(claim)!=FIELDS or type(claim['v']) is not int or claim['v']!=1 or claim['aud']!='crealab-dell-read':
        raise ValueError('scope')
    if any(not valid_id(claim[k]) for k in ('viewer_id','evidence_id','upload_id')):raise ValueError('id')
    now=int(time.time()) if now is None else now
    if type(claim['iat']) is not int or type(claim['exp']) is not int or claim['iat']<0 or claim['exp']-claim['iat']!=60 or claim['iat']>now+5 or claim['exp']<=now:
        raise ValueError('expired')
    return claim

def authorize_signed_read(evidence_id,token,grant,key,public_key,secret_key,fetch=request_json,now=None):
    try:claim=verify_read_grant(grant,key,now)
    except ValueError:raise Denied(403) from None
    if claim['evidence_id']!=evidence_id:raise Denied(404)
    # A grant alone is insufficient: the JWT, fresh profile and RLS are rechecked.
    ref=authorize_v1(evidence_id,token,public_key,secret_key,
        lambda user,_:user.get('id')==claim['viewer_id'],fetch)
    if ref['upload_id']!=claim['upload_id']:raise Denied(404)
    return ref
