"""Split write transport: HTTP has no grant/receipt keys or disk access.
Privileged worker independently verifies grants and file contents and signs receipts.
No listener or production configuration is installed by this module.
"""
import hashlib
import hmac
import os
import socket
import time
import re
from contextlib import contextmanager
from local_broker import peer_uid,send_header,recv_header
from local_upload_grant import verify_grant,save_granted_upload,HEX,MAX
from local_capacity import UPLOAD_DEADLINE,LARGE
from local_upload_receipt import sign_receipt
from local_upload_http import Rejected
from local_durable_store import check_id

def read_body(conn,size):
    if type(size) is not int or not 0<size<=MAX:raise ValueError('invalid size')
    out=bytearray(size);view=memoryview(out);offset=0;deadline=time.monotonic()+UPLOAD_DEADLINE+5
    while offset<size:
        remaining=deadline-time.monotonic()
        if remaining<=0:raise TimeoutError()
        # HTTP validates and buffers up to 30 s before forwarding the body.
        # The private broker still enforces a 35 s absolute deadline.
        conn.settimeout(remaining)
        n=conn.recv_into(view[offset:],min(65536,size-offset))
        if not n:raise EOFError()
        offset+=n
    return bytes(out)

def serve_upload(conn,allowed_uid,grant_key,receipt_key,store,clock=time.time):
    if not isinstance(grant_key,str) or not HEX.fullmatch(grant_key) or not isinstance(receipt_key,str) or not HEX.fullmatch(receipt_key) or hmac.compare_digest(grant_key,receipt_key):
        raise RuntimeError('invalid configuration')
    conn.settimeout(5)
    try:
        if peer_uid(conn)!=allowed_uid:
            send_header(conn,{'status':403});return
        req=recv_header(conn)
        if set(req)!={'grant'}:raise ValueError('invalid request')
        grant=req['grant']
        try:claims=verify_grant(grant,grant_key,int(clock()))
        except ValueError:
            send_header(conn,{'status':401});return
        send_header(conn,{'status':100,'size':claims['size'],'sha256':claims['sha256']})
        data=read_body(conn,claims['size'])
        # Client must half-close after sending the exact authorized bytes.
        conn.settimeout(3)
        if conn.recv(1):
            send_header(conn,{'status':400});return
        if not hmac.compare_digest(hashlib.sha256(data).hexdigest(),claims['sha256']):
            send_header(conn,{'status':422});return
        try:verify_grant(grant,grant_key,int(clock()))
        except ValueError:
            send_header(conn,{'status':401});return
        stored=save_granted_upload(store,grant,grant_key,data,int(clock()))
        result={'status':200,'receipt':sign_receipt(claims,stored,receipt_key,int(clock())),
                'upload_id':claims['upload_id'],'evidence_id':claims['resource_id']}
        send_header(conn,result)
    except (ValueError,EOFError):
        try:send_header(conn,{'status':400})
        except OSError:pass
    except (TimeoutError,socket.timeout):
        try:send_header(conn,{'status':408})
        except OSError:pass
    except Exception:
        try:send_header(conn,{'status':503})
        except OSError:pass

def response_status(reply,expected):
    status=reply.get('status')
    if status!=expected:raise Rejected(status if status in (400,401,403,408,422,429,503) else 503)

@contextmanager
def broker_session(path,grant,broker_uid):
    """Run in the unprivileged HTTP process; no signing key is present."""
    try:
        with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as conn:
            conn.settimeout(5);conn.connect(path)
            if peer_uid(conn)!=broker_uid:raise Rejected(503)
            send_header(conn,{'grant':grant})
            reply=recv_header(conn);response_status(reply,100)
            size=reply.get('size');sha=reply.get('sha256')
            if set(reply)!={'status','size','sha256'} or type(size) is not int or not 0<size<=MAX or not isinstance(sha,str) or not HEX.fullmatch(sha):
                raise Rejected(503)
            called=False
            def finish(data):
                nonlocal called
                if called or not isinstance(data,bytes) or len(data)!=size or not hmac.compare_digest(hashlib.sha256(data).hexdigest(),sha):raise Rejected(422)
                called=True
                conn.settimeout(10);conn.sendall(data);conn.shutdown(socket.SHUT_WR)
                conn.settimeout(300 if LARGE else 180)
                result=recv_header(conn);response_status(result,200)
                if set(result)!={'status','receipt','upload_id','evidence_id'} or not isinstance(result['receipt'],str) or not 50<=len(result['receipt'])<=8192:
                    raise Rejected(503)
                check_id(result['upload_id']);check_id(result['evidence_id'])
                return {k:result[k] for k in ('receipt','upload_id','evidence_id')}
            yield {'size':size,'sha256':sha},finish
    except Rejected:raise
    except (OSError,EOFError,ValueError):raise Rejected(503) from None
