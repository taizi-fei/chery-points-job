"""Experimental Chery position-challenge solver: HTTP + isolated provider JS, no browser."""
import base64,hashlib,io,json,re,time
from urllib.parse import urljoin,urlsplit
import requests
from .captcha import CaptchaTicket,validate_captcha_proof
from .captcha_runtime import MacSandboxRuntime,UnixWorkerRuntime
from .errors import ProtocolError

class CaptchaUnresolved(ProtocolError):pass

class ProtocolCaptchaSolver:
    def __init__(self,*,runtime=None,http=None,timeout=20,max_challenges=2,clock=time.monotonic):
        if not 1<=timeout<=60 or type(max_challenges) is not int or not 1<=max_challenges<=2:raise ValueError('Invalid CAPTCHA solve bounds')
        try:import numpy as np;from PIL import Image
        except ImportError:raise ProtocolError('Install chery-vehicle-sdk[protocol]') from None
        self._np=np;self._Image=Image;self._runtime=runtime or MacSandboxRuntime();self._http=http or requests.Session();self._timeout=timeout;self._max_challenges=max_challenges;self._clock=clock
        if http is None:self._http.trust_env=False
    def __repr__(self):return '<ProtocolCaptchaSolver [redacted]>'
    def _remaining(self,deadline):
        n=deadline-self._clock()
        if n<=0:raise CaptchaUnresolved('CAPTCHA solve timeout')
        return max(0.01,n)
    @staticmethod
    def _url(path,kind):
        u=urlsplit(urljoin('https://turing.captcha.qcloud.com',path))
        allowed={'init':'/cap_union_prehandle','image':'/cap_union_new_getcapbysig','script':'/tdc.js','verify':'/cap_union_new_verify'}
        if u.scheme!='https' or u.hostname!='turing.captcha.qcloud.com' or u.port not in (None,443) or u.username is not None or u.fragment or u.path!=allowed[kind]:raise CaptchaUnresolved('Unexpected CAPTCHA resource')
        return u.geturl()
    def _request(self,method,path,kind,deadline,**kwargs):
        remaining=self._remaining(deadline)
        try:
            r=self._http.request(method,self._url(path,kind),timeout=min(15,remaining),allow_redirects=False,stream=True,**kwargs)
            if r.status_code!=200:raise CaptchaUnresolved('CAPTCHA provider HTTP failure')
            data=bytearray()
            for chunk in r.iter_content(16384):
                self._remaining(deadline);data.extend(chunk)
                if len(data)>2000000:raise CaptchaUnresolved('CAPTCHA resource too large')
            return bytes(data)
        except requests.RequestException:raise CaptchaUnresolved('CAPTCHA provider unavailable; no retry') from None
        finally:
            if 'r' in locals():r.close()
    def _pixels(self,raw,mode):
        try:
            image=self._Image.open(io.BytesIO(raw))
            if image.format!='PNG' or image.width*image.height>4000000 or max(image.size)>4096:raise CaptchaUnresolved('Unsupported image bounds')
            return image.convert(mode)
        except CaptchaUnresolved:raise
        except Exception:raise CaptchaUnresolved('Invalid CAPTCHA image') from None
    def _locate(self,bg_raw,sprite_raw,dyn,deadline):
        np=self._np;bg=np.asarray(self._pixels(bg_raw,'RGB'),dtype=np.float32);sprite=self._pixels(sprite_raw,'RGBA')
        cfg=dyn.get('bg_elem_cfg',{});elements=[e for e in dyn.get('fg_elem_list',[]) if e.get('move_cfg',{}).get('data_type')==['DynAnswerType_POS']]
        if cfg.get('sprite_pos')!=[0,0] or cfg.get('size_2d',[None])[0]!=bg.shape[1] or len(elements)!=1:raise CaptchaUnresolved('Unsupported CAPTCHA layout')
        e=elements[0]
        try:
            sx,sy=e['sprite_pos'];w,h=e['size_2d'];initial_x,y=e['init_pos'];ident=e['id'];move=e['move_cfg']
            if any(type(v) is not int for v in (sx,sy,w,h,initial_x,y,ident)) or w<4 or h<4 or max(w,h)>512 or min(sx,sy,initial_x,y)<0 or sx+w>sprite.width or sy+h>sprite.height or y+h>bg.shape[0] or move.get('move_factor')!=[1,0]:raise ValueError()
            limits=re.fullmatch(r'x>=([0-9]+)&&x<=([0-9]+)',move.get('track_limit',''))
            if limits is None:raise ValueError()
            lo=max(initial_x,int(limits[1]));hi=min(bg.shape[1]-w,int(limits[2]))
            if lo>hi:raise ValueError()
        except (ValueError,TypeError,KeyError):raise CaptchaUnresolved('Unsupported CAPTCHA movement') from None
        piece=np.asarray(sprite.crop((sx,sy,sx+w,sy+h)),dtype=np.float32);mask=piece[:,:,3]>250
        for _ in range(2):mask=mask&np.roll(mask,1,0)&np.roll(mask,-1,0)&np.roll(mask,1,1)&np.roll(mask,-1,1)
        if mask.sum()<16:raise CaptchaUnresolved('CAPTCHA image candidate unresolved')
        a=piece[:,:,:3].mean(2)[mask];a=a-a.mean();norm=np.linalg.norm(a);scores=[]
        if norm<1:raise CaptchaUnresolved('CAPTCHA image candidate unresolved')
        gray=bg.mean(2)
        for x in range(lo,hi+1):
            if x%32==0:self._remaining(deadline)
            b=gray[y:y+h,x:x+w][mask];b=b-b.mean();den=norm*np.linalg.norm(b);score=float(np.dot(a,b)/den) if den else -1;scores.append((score,x))
        scores.sort(reverse=True);best=scores[0];other=next((v for v in scores if abs(v[1]-best[1])>10),(-1,0))
        if best[0]<0.65 or best[0]-other[0]<0.15:raise CaptchaUnresolved('CAPTCHA image candidate unresolved')
        return [{'elem_id':ident,'type':'DynAnswerType_POS','data':str(best[1])+','+str(y)}]
    def _workload(self,cfg,deadline):
        if not cfg:return {}
        prefix=cfg.get('prefix');target=cfg.get('md5')
        if not isinstance(prefix,str) or not prefix or len(prefix)>4096 or not isinstance(target,str) or re.fullmatch('[0-9a-f]{32}',target) is None:raise CaptchaUnresolved('Invalid workload configuration')
        started=self._clock()
        for number in range(200000):
            if number%256==0:
                self._remaining(deadline)
                if self._clock()-started>1:break
            answer=prefix+str(number)
            if hashlib.md5(answer.encode('utf-8')).hexdigest()==target:return {'pow_answer':answer,'pow_calc_time':max(0,round((self._clock()-started)*1000))}
        raise CaptchaUnresolved('CAPTCHA workload bounds exceeded')
    def solve_proof(self):
        deadline=self._clock()+self._timeout
        try:
            for attempt in range(self._max_challenges):
                params={'aid':'191544327','protocol':'https','accver':'1','showtype':'popup','ua':base64.b64encode(self._http.headers.get('User-Agent','CheryProtocolClient').encode()).decode(),'noheader':'1','fb':'0','clientype':'2','lang':'zh-cn','entry_url':'http://127.0.0.1/chery-captcha','callback':'sdkChallenge'}
                raw=self._request('GET','/cap_union_prehandle','init',deadline,params=params).decode('utf-8');match=re.fullmatch(r'sdkChallenge\((.*)\);?',raw.strip(),re.S);p=json.loads(match.group(1) if match else raw)
                if p.get('state')!=1:raise CaptchaUnresolved('Unexpected CAPTCHA initialization result')
                dyn=p['data']['dyn_show_info'];cfg=p['data']['comm_captcha_cfg'];bg=self._request('GET',dyn['bg_elem_cfg']['img_url'],'image',deadline);sprite=self._request('GET',dyn['sprite_url'],'image',deadline)
                try:ans=self._locate(bg,sprite,dyn,deadline)
                except CaptchaUnresolved as e:
                    if str(e)=='CAPTCHA image candidate unresolved' and attempt+1<self._max_challenges:continue
                    raise
                script=self._request('GET',cfg['tdc_path'],'script',deadline,params={'appid':'191544327'}).decode('utf-8')
                fields=self._runtime.run(script,timeout=min(5,self._remaining(deadline)))
                fields.update(sess=p['sess'],ans=json.dumps(ans,separators=(',',':')))
                if not fields.get('tkid'):fields.pop('tkid',None)
                fields.update(self._workload(cfg.get('pow_cfg'),deadline))
                # At most ONE verification POST. A failure never causes another submission.
                raw=self._request('POST','/cap_union_new_verify','verify',deadline,data=fields);fields.clear();p.clear();result=json.loads(raw)
                if type(result.get('errorCode')) not in (str,int) or str(result['errorCode'])!='0':raise CaptchaUnresolved('CAPTCHA verification rejected')
                return validate_captcha_proof({'platform':4,'ticket':result.get('ticket'),'randstr':result.get('randstr')})
            raise CaptchaUnresolved('CAPTCHA image candidate unresolved')
        except CaptchaUnresolved:raise
        except Exception:raise CaptchaUnresolved('CAPTCHA solve failed; not retried') from None

class LocalCaptchaSolver:
    """Same solve(phone) interface as the HTTPS helper client; optional [protocol] install."""
    def __init__(self,**kwargs):self._engine=ProtocolCaptchaSolver(**kwargs)
    def solve(self,phone):
        if not isinstance(phone,str) or re.fullmatch('[0-9]{11}',phone) is None:raise ValueError('Invalid phone')
        start=time.monotonic();return CaptchaTicket(phone,self._engine.solve_proof(),started=start)
