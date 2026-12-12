"""Staged adapters. No keys on HTTP side; no live service is started here."""
from local_http import make_handler
from local_broker import request,read_reply,serve_one
from local_read_capability import authorize_signed_read
from local_read_v1 import read_v1
from local_read_auth import request_json

def signed_http_handler(socket_path,broker_uid,origins):
    if not origins:raise ValueError('explicit origins required')
    return make_handler(lambda eid,token,grant:request(socket_path,eid,token,broker_uid,grant=grant),
        read_reply,origins,transfers=2,signed=True)

def serve_signed(conn,http_uid,store,key,public_key,secret_key,fetch=request_json):
    return serve_one(conn,http_uid,
        lambda eid,token,grant:authorize_signed_read(eid,token,grant,key,public_key,secret_key,fetch),
        lambda ref:read_v1(ref,store),signed=True)
