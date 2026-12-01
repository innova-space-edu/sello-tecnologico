"""Short-lived browser media capabilities, stored only in RAM.
A ticket is scoped to one evidence; every redemption still requires real RLS authorization.
Never use a ticket as a session credential or log ticket URLs.
"""
import hashlib
import secrets
import threading
import time
import re
from local_read_auth import UUID, JWT, Denied
TICKET=re.compile(r'[A-Za-z0-9_-]{43}')
class TicketStore:
    def __init__(self,ttl=300,limit=64,per_session=4,clock=time.monotonic):
        if not 1<=ttl<=300 or not 1<=limit<=256 or not 1<=per_session<=limit:
            raise ValueError('invalid limits')
        self.ttl=ttl;self.limit=limit;self.per_session=per_session;self.clock=clock
        self.lock=threading.Lock();self.entries={}
    def purge(self,now):
        for key,entry in list(self.entries.items()):
            if entry[0]<=now:del self.entries[key]
    def issue(self,eid,jwt):
        if not isinstance(eid,str) or not UUID.fullmatch(eid) or not isinstance(jwt,str) or not 20<=len(jwt)<=8192 or not JWT.fullmatch(jwt):
            raise Denied(401)
        with self.lock:
            now=self.clock();self.purge(now)
            if len(self.entries)>=self.limit or sum(e[2]==jwt for e in self.entries.values())>=self.per_session:
                raise Denied(429)
            cap=secrets.token_urlsafe(32)
            key=hashlib.sha256(cap.encode()).digest()
            self.entries[key]=(now+self.ttl,eid,jwt)
            return cap
    def redeem(self,eid,cap):
        if not isinstance(cap,str) or not TICKET.fullmatch(cap):
            raise Denied(401)
        with self.lock:
            now=self.clock();self.purge(now)
            entry=self.entries.get(hashlib.sha256(cap.encode()).digest())
            if not entry or entry[1]!=eid:raise Denied(404)
            return entry[2]
