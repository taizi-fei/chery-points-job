"""Private, bounded helper. This process never logs in, sends SMS or controls a vehicle."""
import argparse,hmac,json,os,threading,time
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from .protocol_captcha import ProtocolCaptchaSolver,CaptchaUnresolved
from .captcha_runtime import UnixWorkerRuntime

class CaptchaService:
    def __init__(self,token,solver_factory,clock=time.monotonic):
        if not isinstance(token,str) or len(token)<24 or any(ord(c)<33 or ord(c)>126 for c in token):raise ValueError('Set a private service token of at least 24 printable ASCII characters')
        self.token=token;self.factory=solver_factory;self.clock=clock;self.gate=threading.Lock();self.lock=threading.Lock();self.last=None
    def handle(self,authorization,body):
        if not isinstance(authorization,str) or not authorization.isascii() or not hmac.compare_digest(authorization,'Bearer '+self.token):return 401,{'status':401,'code':'unauthorized'}
        if body!={}:return 400,{'status':400,'code':'empty_body_required'}
        if not self.gate.acquire(blocking=False):return 429,{'status':429,'code':'busy'}
        try:
            with self.lock:
                now=self.clock()
                if self.last is not None and now-self.last<30:return 429,{'status':429,'code':'rate_limited'}
                self.last=now
            try:proof=self.factory().solve_proof()
            except Exception:return 422,{'status':422,'code':'captcha_unresolved'}
            return 200,{'status':200,'data':proof}
        finally:self.gate.release()

class Handler(BaseHTTPRequestHandler):
    service=None
    def log_message(self,*args):pass
    def reply(self,status,value):
        b=json.dumps(value,separators=(',',':')).encode();self.send_response(status);self.send_header('Content-Type','application/json');self.send_header('Cache-Control','no-store');self.send_header('Content-Length',str(len(b)));self.end_headers();self.wfile.write(b)
    def do_GET(self):
        self.reply(200,{'status':'ready'}) if self.path=='/health' else self.reply(404,{'status':404})
    def do_POST(self):
        if self.path!='/v1/captcha/solve':return self.reply(404,{'status':404})
        self.connection.settimeout(5)
        try:
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<=1024:return self.reply(400,{'status':400})
            body=json.loads(self.rfile.read(n))
        except Exception:return self.reply(400,{'status':400})
        status,value=self.service.handle(self.headers.get('Authorization'),body);self.reply(status,value)

def main():
    p=argparse.ArgumentParser();p.add_argument('--host',default='127.0.0.1');p.add_argument('--port',type=int,default=6580);args=p.parse_args()
    token=os.environ.get('CAPTCHA_SERVICE_TOKEN','');socket=os.environ.get('CAPTCHA_WORKER_SOCKET')
    factory=(lambda:ProtocolCaptchaSolver(runtime=UnixWorkerRuntime(socket))) if socket else ProtocolCaptchaSolver
    Handler.service=CaptchaService(token,factory)
    server=ThreadingHTTPServer((args.host,args.port),Handler);server.daemon_threads=True;server.serve_forever()
if __name__=='__main__':main()
