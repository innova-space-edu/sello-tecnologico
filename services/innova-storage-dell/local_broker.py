"""Private Unix-socket protocol for the Dell reader.

The HTTP process sends ONLY evidence UUID and user JWT (plus a signed read grant in local-v1 mode). The broker authorizes
each request itself and resolves trusted catalog metadata. It never accepts
a filename, digest, bucket, privileged API key, or command from the HTTP side.
Staging module: no service is installed or exposed by importing it.
"""
import json
import socket
import struct
import os
import hashlib
import re
from local_read_auth import Denied, UUID, JWT, media_type
from local_capacity import LIMIT, LARGE

MAX=100_000_000
HEADER_MAX=16_384
READ_GRANT=re.compile(r'[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+')
ALLOWED_STATUS={401,403,404,429,503}

def recv_exact(conn,n):
    if type(n) is not int or n<0 or n>MAX:
        raise ValueError('invalid length')
    data=bytearray(n)
    view=memoryview(data)
    pos=0
    while pos<n:
        got=conn.recv_into(view[pos:],min(n-pos,256*1024))
        if not got:raise EOFError('short frame')
        pos+=got
    return bytes(data)

def send_header(conn,obj):
    data=json.dumps(obj,separators=(',',':'),ensure_ascii=True).encode('ascii')
    if not 0<len(data)<=HEADER_MAX:raise ValueError('invalid header')
    conn.sendall(struct.pack('!I',len(data))+data)

def recv_header(conn):
    n=struct.unpack('!I',recv_exact(conn,4))[0]
    if not 0<n<=HEADER_MAX:raise ValueError('invalid frame')
    obj=json.loads(recv_exact(conn,n))
    if type(obj) is not dict:raise ValueError('invalid message')
    return obj

def peer_uid(conn):
    return struct.unpack('3i',conn.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,struct.calcsize('3i')))[1]

def serve_one(conn,allowed_uid,authorize,read,*,signed=False):
    """One request, bounded input; caller closes socket after return."""
    conn.settimeout(15)
    if peer_uid(conn)!=allowed_uid:
        send_header(conn,{'status':403});return
    try:
        req=recv_header(conn)
        if signed:
            if set(req)!={'evidence_id','token','grant'}:raise Denied(400)
            grant=req['grant']
            if not isinstance(grant,str) or not 50<=len(grant)<=2048 or not READ_GRANT.fullmatch(grant):raise Denied(403)
        elif set(req) not in ({'evidence_id','token'},{'evidence_id','token','metadata_only'}) or ('metadata_only' in req and req['metadata_only'] is not True):
            raise Denied(400)
        eid,token=req['evidence_id'],req['token']
        if not isinstance(eid,str) or not UUID.fullmatch(eid):
            raise Denied(404)
        if not isinstance(token,str) or not 20<=len(token)<=8192 or not JWT.fullmatch(token):
            raise Denied(401)
        ref=authorize(eid,token,grant) if signed else authorize(eid,token)
        size=ref['size']
        if type(size) is not int or not 0<size<=(LIMIT if signed else MAX):
            raise Denied(404)
        if req.get('metadata_only') is True:
            send_header(conn,{'status':200,'size':size,'mime':media_type(ref['mime'])});return
        data=read(ref)
        if not isinstance(data,bytes) or len(data)!=size or hashlib.sha256(data).hexdigest()!=ref['sha256']:
            raise RuntimeError('integrity')
        mime=media_type(ref['mime'])
    except Denied as e:
        send_header(conn,{'status':e.status if e.status in ALLOWED_STATUS|{400} else 503});return
    except (ValueError,EOFError):
        send_header(conn,{'status':400});return
    except LookupError:
        send_header(conn,{'status':404});return
    except Exception:
        send_header(conn,{'status':503});return
    # No metadata about file path, project owner, or keys leaves the broker.
    send_header(conn,{'status':200,'size':size,'mime':mime})
    view=memoryview(data)
    for offset in range(0,size,256*1024):
        conn.sendall(view[offset:offset+256*1024])

def request_on(conn,evidence_id,token,broker_uid,metadata_only=False,*,grant=None):
    conn.settimeout(180 if grant is not None and LARGE else 60)
    if peer_uid(conn)!=broker_uid:raise Denied(503)
    msg={'evidence_id':evidence_id,'token':token}
    if grant is not None:
        if metadata_only:raise Denied(503)
        msg['grant']=grant
    if metadata_only:msg['metadata_only']=True
    send_header(conn,msg)
    reply=recv_header(conn)
    status=reply.get('status')
    if status!=200:raise Denied(status if status in ALLOWED_STATUS else 503)
    if set(reply)!= {'status','size','mime'} or type(reply['size']) is not int or not 0<reply['size']<=(LIMIT if grant is not None else MAX):
        raise Denied(503)
    mime=reply['mime']
    if not isinstance(mime,str) or media_type(mime)!=mime:
        # octet-stream is the safe default for non-inline media.
        raise Denied(503)
    if metadata_only:return {'size':reply['size'],'mime':mime}
    return {'size':reply['size'],'mime':mime,'data':recv_exact(conn,reply['size'])}

def request(socket_path,evidence_id,token,broker_uid,metadata_only=False,*,grant=None):
    try:
        with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as conn:
            conn.settimeout(10)
            conn.connect(socket_path)
            return request_on(conn,evidence_id,token,broker_uid,metadata_only,grant=grant)
    except Denied:raise
    except (OSError,EOFError,ValueError):raise Denied(503) from None

def read_reply(ref):
    """Adapter for existing local_http.make_handler; no key or path access."""
    return ref['data']
