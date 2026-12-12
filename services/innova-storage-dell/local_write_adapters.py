"""Staging adapters for existing GPG and ClamAV. No network or listener.
The initial write smoke is limited to 1 MiB; production scanner limits and
service isolation must be verified before enabling real uploads.
"""
import os
import re
import stat
import subprocess
from pathlib import Path

from local_capacity import LIMIT
SMOKE_MAX=LIMIT
GPG_HOME=Path('/var/lib/crealab-backup/gnupg')
GPG_PASS=Path('/etc/crealab-backup/gpg.pass')
SCAN_CMD=('/usr/bin/docker','exec','-i','intranet-antivirus','clamdscan','--stream','--no-summary','-')

class GPGAdapter:
    def __init__(self,home=GPG_HOME,passfile=GPG_PASS):
        home=Path(home);passfile=Path(passfile)
        h=home.lstat();p=passfile.lstat()
        if not stat.S_ISDIR(h.st_mode) or not stat.S_ISREG(p.st_mode) or h.st_uid!=os.geteuid() or p.st_uid!=os.geteuid() or h.st_mode&0o077 or p.st_mode&0o077 or not p.st_size:
            raise RuntimeError('unsafe GPG configuration')
        self.base=['/usr/bin/gpg','--no-options','--homedir',str(home),'--batch','--yes','--pinentry-mode','loopback','--passphrase-file',str(passfile),'--no-symkey-cache']
    def run(self,args,data,limit):
        if not isinstance(data,bytes) or not 0<len(data)<=SMOKE_MAX+2_000_000 or not 0<limit<=SMOKE_MAX+2_000_000:
            raise ValueError('staging limit')
        result=subprocess.run(self.base+['--max-output',str(limit),'--output','-']+args,input=data,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=45,check=False)
        if result.returncode or not 0<len(result.stdout)<=limit:
            raise RuntimeError('GPG failed')
        return result.stdout
    def encrypt(self,data):
        if len(data)>SMOKE_MAX:raise ValueError('staging limit')
        return self.run(['--symmetric','--cipher-algo','AES256','--compress-algo','none'],data,len(data)+2_000_000)
    def decrypt(self,data,limit):
        if limit>SMOKE_MAX:raise ValueError('staging limit')
        return self.run(['--decrypt'],data,limit)

def classify_scan(result):
    if not isinstance(result.stdout,bytes) or len(result.stdout)>16384:return 'error'
    lines=result.stdout.decode('utf-8','replace').strip().splitlines()
    if result.returncode==0 and len(lines)==1 and re.fullmatch(r'(?:stream|stdin|-): OK',lines[0],re.I):return 'clean'
    if result.returncode==1 and len(lines)==1 and re.fullmatch(r'(?:stream|stdin|-): [^\r\n]+ FOUND',lines[0],re.I):return 'infected'
    return 'error'

def scan_result(data):
    if not isinstance(data,bytes) or not 0<len(data)<=SMOKE_MAX:raise ValueError('staging limit')
    result=subprocess.run(SCAN_CMD,input=data,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=45,check=False)
    return classify_scan(result)

def scan_clean(data):return scan_result(data)=='clean'
