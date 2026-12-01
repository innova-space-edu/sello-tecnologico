#!/usr/bin/env python3
"""Real ticket playback test; optionally exercise the fixed public Funnel hostname.
Never prints a ticket, URL with capability, credentials, or downloaded bytes.
"""
import hashlib,importlib.util,json,os,re,sys,time,urllib.request,urllib.error
from pathlib import Path
E='93a03b17-256b-491e-9883-cbd99f7d0d28'
SIZE=37003028
SHA='cad34b091cd01cc485c485a4d660425aa69d0311d61834459ca730dda701bae7'
PREFIX='/v1/evidences/'+E
PUBLIC='https://servidordebian.tailef3faa.ts.net:10000'
LOCAL='http://127.0.0.1:8793'
def main():
    if not __debug__ or os.geteuid()!=0 or not sys.stdin.isatty() or sys.argv[1:] not in ([],['--public']):
        raise RuntimeError('Run interactively with sudo')
    base=PUBLIC if sys.argv[1:] else LOCAL
    spec=importlib.util.spec_from_file_location('auth_smoke',Path(__file__).with_name('smoke-authenticated-local.py'))
    helper=importlib.util.module_from_spec(spec);spec.loader.exec_module(helper)
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),helper.NoRedirect())
    def req(path,method='GET',headers=None):
        if not path.startswith('/v1/evidences/'):raise RuntimeError('invalid path')
        try:return opener.open(urllib.request.Request(base+path,method=method,headers=headers or {},data=b'' if method=='POST' else None),timeout=180)
        except urllib.error.HTTPError as e:return e
    def expect(r,status):
        if r.status!=status:raise RuntimeError(f'Expected HTTP {status}, received {r.status}')
    with req(PREFIX+'/ticket','POST') as r:expect(r,401)
    print('PASS: emisión anónima rechazada',flush=True)
    public,_=helper.local_keys()
    token=helper.login(public)
    try:
        start=time.monotonic()
        with req(PREFIX+'/ticket','POST',{'Authorization':'Bearer '+token}) as r:
            expect(r,200)
            assert r.headers['Cache-Control']=='private, no-store'
            entry=json.loads(r.read(4097))
        path=entry['path']
        assert re.fullmatch(re.escape(PREFIX)+r'/media/[A-Za-z0-9_-]{43}',path)
        assert entry['expires_in']==300 and entry['size_bytes']==SIZE and entry['mime_type']=='video/quicktime'
        print(f'PASS: ticket real emitido en {time.monotonic()-start:.2f}s, sin transferencia del video',flush=True)
        with req(path.replace(E,'35128210-7c7c-42c9-bec8-113b068fa02c')) as r:expect(r,404)
        print('PASS: ticket no permite acceder a otra evidencia',flush=True)
        with req(path,headers={'Range':'bytes=0-1023'}) as r:
            expect(r,206)
            assert r.headers['Content-Range']==f'bytes 0-1023/{SIZE}'
            first=r.read(1025);assert len(first)==1024
        print('PASS: HTTP 206 usando ticket, sin JWT en solicitud de video',flush=True)
        start=time.monotonic()
        with req(path) as r:
            expect(r,200);digest=hashlib.sha256();n=0
            while True:
                chunk=r.read(1024*1024)
                if not chunk:break
                if n==0:assert chunk[:1024]==first
                n+=len(chunk);assert n<=SIZE
                digest.update(chunk)
            assert n==SIZE and digest.hexdigest()==SHA
        print(f'PASS: {n} bytes desde Dell, SHA256 correcto, {time.monotonic()-start:.2f}s',flush=True)
        print('PASS: '+('Funnel HTTPS' if base==PUBLIC else 'gateway local')+'; sin guardar archivos, sin Supabase Storage ni R2',flush=True)
    finally:helper.logout(public,token)
if __name__=='__main__':
    try:main()
    except RuntimeError as e:
        s=str(e);print('FAIL: '+(s if re.fullmatch(r'Expected HTTP [0-9]+, received [0-9]+',s) else type(e).__name__),file=sys.stderr);sys.exit(1)
    except Exception as e:
        print('FAIL: '+type(e).__name__,file=sys.stderr);sys.exit(1)
