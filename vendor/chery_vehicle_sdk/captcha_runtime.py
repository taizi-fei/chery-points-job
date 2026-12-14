"""Isolated execution adapters; node:vm alone is NOT the security boundary."""
import http.client,json,os,shutil,socket,subprocess,sys,tempfile
from pathlib import Path
from .errors import ProtocolError

def _result(raw):
    if len(raw)>65536:raise ProtocolError('CAPTCHA runtime output too large')
    try:value=json.loads(raw)
    except (ValueError,TypeError):raise ProtocolError('Invalid CAPTCHA runtime result') from None
    if not isinstance(value,dict) or not all(isinstance(value.get(k),str) and value[k] for k in ('collect','eks')):raise ProtocolError('Missing CAPTCHA runtime parameters')
    if len(value['collect'].encode())>32768 or len(value['eks'].encode())>16384 or type(value.get('tlg')) is not int or value['tlg']!=len(value['collect'].encode('utf-16-le'))//2:raise ProtocolError('Invalid CAPTCHA runtime parameter bounds')
    return value

class MacSandboxRuntime:
    def __init__(self,node=None):
        if sys.platform!='darwin':raise ProtocolError('Use the isolated Unix-socket worker on this platform')
        candidate=node or shutil.which('node')
        if not candidate:raise ProtocolError('Node.js 22 or newer is required')
        self.node=Path(candidate).resolve();self.worker=Path(__file__).with_name('captcha_worker.cjs').resolve()
    def run(self,script,timeout=5):
        q=lambda p:json.dumps(str(p));profile='''(version 1)
(allow default)
(deny network*)
(deny process-fork)
(deny file-write*)
(deny process-exec (require-not (literal NODE)))
(deny file-read-data (require-not (require-any (literal "/") (subpath "/System") (subpath "/usr") (subpath "/Library/Apple/System/Library") (subpath "/private/var/db/dyld") (subpath "/dev") (literal "/dev/urandom") (literal "/dev/random") (literal NODE) (literal WORKER))))
'''.replace('NODE',q(self.node)).replace('WORKER',q(self.worker))
        with tempfile.TemporaryDirectory(prefix='chery-captcha-runtime-') as d:
            path=Path(d)/'worker.sb';path.write_text(profile)
            try:r=subprocess.run(['/usr/bin/sandbox-exec','-f',str(path),str(self.node),'--no-addons','--max-old-space-size=96',str(self.worker)],input=json.dumps({'script':script}),text=True,capture_output=True,timeout=min(5,timeout),cwd=d,env={'PATH':'/usr/bin:/bin','TZ':'UTC'})
            except (OSError,subprocess.TimeoutExpired):raise ProtocolError('Isolated CAPTCHA runtime unavailable') from None
        if r.returncode!=0:raise ProtocolError('Isolated CAPTCHA runtime failed')
        return _result(r.stdout)

class _UnixHTTP(http.client.HTTPConnection):
    def __init__(self,path,timeout):super().__init__('localhost',timeout=timeout);self.path=path
    def connect(self):
        self.sock=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM);self.sock.settimeout(self.timeout);self.sock.connect(self.path)
class UnixWorkerRuntime:
    def __init__(self,path):
        if not isinstance(path,str) or not path.startswith('/'):raise ValueError('Absolute worker socket path required')
        self.path=path
    def run(self,script,timeout=5):
        c=_UnixHTTP(self.path,min(5,timeout))
        try:
            c.request('POST','/execute',body=json.dumps({'script':script}),headers={'Content-Type':'application/json'});r=c.getresponse();raw=r.read(65537)
            if r.status!=200:raise ProtocolError('CAPTCHA worker rejected execution')
            return _result(raw)
        except (OSError,http.client.HTTPException):raise ProtocolError('CAPTCHA worker unavailable') from None
        finally:c.close()
