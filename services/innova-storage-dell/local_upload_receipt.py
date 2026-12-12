"""Signed durable-write confirmation. Separate domain and key from upload grants."""
import base64
import hashlib
import hmac
import json
import time
from local_upload_grant import HEX

def sign_receipt(claims,stored,key,now=None):
    if not isinstance(key,str) or not HEX.fullmatch(key):raise ValueError('invalid receipt configuration')
    fields=('upload_id','actor_id','resource_id','bucket','filename','mime','size','sha256')
    if any(stored.get(f)!=claims.get(f) for f in fields) or stored.get('version')!=1:
        raise RuntimeError('durable reference mismatch')
    if not isinstance(stored.get('encrypted_sha256'),str) or not HEX.fullmatch(stored['encrypted_sha256']):
        raise RuntimeError('missing ciphertext digest')
    now=int(time.time()) if now is None else now
    r={k:claims[k] for k in fields}
    r.update(v=1,aud='crealab-dell-receipt',project_id=claims['project_id'],operation=claims['operation'],
             encrypted_sha256=stored['encrypted_sha256'],iat=now,exp=now+900)
    payload=base64.urlsafe_b64encode(json.dumps(r,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode()).rstrip(b'=').decode()
    mac=hmac.digest(bytes.fromhex(key),b'crealab-receipt-v1.'+payload.encode(),'sha256')
    return payload+'.'+base64.urlsafe_b64encode(mac).rstrip(b'=').decode()
