"""Explicit opt-in access to a self-hosted, browserless Chery challenge service."""
import copy,json,re,threading,time
from urllib.parse import urlsplit
import requests
from .errors import ProtocolError,TransportError,BusinessError
from .slider import PROFILE

def validate_captcha_proof(value):
    if not isinstance(value,dict) or type(value.get('platform')) not in (int,float) or value['platform']!=4:raise ProtocolError('Invalid CAPTCHA proof')
    p=copy.deepcopy(value)
    for key,limit in [('ticket',16384),('randstr',1024)]:
        text=p.get(key)
        if not isinstance(text,str) or not text or len(text.encode())>limit or any(ord(c)<33 or ord(c)==127 for c in text):raise ProtocolError('Invalid CAPTCHA proof')
    if p['ticket'].startswith(('terror_','trerror_')):raise ProtocolError('CAPTCHA fallback is not a verified ticket')
    for key in ('ret','errorCode'):
        if key in p and (type(p[key]) not in (int,float) or p[key]!=0):raise ProtocolError('CAPTCHA verification failed')
    for key in ('appkey','scene'):
        if key in p and p[key]!=PROFILE[key]:raise ProtocolError('CAPTCHA context mismatch')
        p[key]=PROFILE[key]
    if len(json.dumps(p,allow_nan=False).encode())>32768:raise ProtocolError('CAPTCHA proof too large')
    return p

class CaptchaTicket:
    """Phone-bound, in-memory, one-use result. Service validity is still checked by Chery."""
    def __init__(self,phone,proof,*,clock=time.monotonic,started=None):
        if not isinstance(phone,str) or re.fullmatch('[0-9]{11}',phone) is None:raise ValueError('Invalid phone')
        self._phone=phone;self._proof=validate_captcha_proof(proof);self._clock=clock;self._deadline=(clock() if started is None else started)+120;self._lock=threading.Lock()
    def __repr__(self):return '<CaptchaTicket [redacted]>'
    def consume(self,phone):
        with self._lock:
            if phone!=self._phone or self._proof is None or self._clock()>=self._deadline:raise ProtocolError('CAPTCHA ticket expired, consumed or bound to another phone')
            p=self._proof;self._proof=None;return copy.deepcopy(p)

class CaptchaSolver:
    """HTTPS-only private helper client. No phone or account credentials go to the helper."""
    def __init__(self,base_url,token,*,http=None,timeout=30,clock=time.monotonic):
        try:u=urlsplit(base_url);port=u.port
        except (ValueError,TypeError):raise ValueError('Invalid CAPTCHA service URL') from None
        if u.scheme!='https' or not u.hostname or u.username is not None or u.password is not None or u.query or u.fragment or any(c.isspace() for c in base_url) or (port is not None and not 1<=port<=65535):raise ValueError('CAPTCHA service requires a clean HTTPS URL')
        if not isinstance(token,str) or not token or any(ord(c)<33 or ord(c)>126 for c in token) or not 0<timeout<=60:raise ValueError('Invalid CAPTCHA helper settings')
        self._url=base_url.rstrip('/')+'/v1/captcha/solve';self._token=token;self._http=http or requests.Session();self._timeout=timeout;self._clock=clock
        if http is None:self._http.trust_env=False
    def __repr__(self):return '<CaptchaSolver [redacted]>'
    def solve(self,phone):
        if not isinstance(phone,str) or re.fullmatch('[0-9]{11}',phone) is None:raise ValueError('Invalid phone')
        start=self._clock()
        try:r=self._http.request('POST',self._url,headers={'Authorization':'Bearer '+self._token,'Content-Type':'application/json'},data='{}',timeout=self._timeout,allow_redirects=False)
        except requests.RequestException:raise TransportError('CAPTCHA helper unavailable; not retried') from None
        if r.status_code!=200:raise TransportError('CAPTCHA helper HTTP '+str(r.status_code))
        try:
            if len(r.content)>65536:raise ProtocolError('CAPTCHA helper response too large')
            value=r.json()
        except (ValueError,TypeError):raise ProtocolError('Invalid CAPTCHA helper response') from None
        if not isinstance(value,dict) or type(value.get('status')) is not int or value['status']!=200:raise ProtocolError('CAPTCHA helper did not return success')
        return CaptchaTicket(phone,value.get('data'),clock=self._clock,started=start)
