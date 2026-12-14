"""Legitimate human slider UI session; never solves challenges or sends requests itself."""
import copy,json,re,secrets,time,threading
from functools import wraps
def _guard(fn):
    @wraps(fn)
    def wrapped(self,*a,**k):
        with self._lock:return fn(self,*a,**k)
    return wrapped
from urllib.parse import urlencode,urlsplit
PROFILE={'page_url': 'https://hybrid-sapp.chery.cn/pages/switch/indexTX', 'appkey': 'FFFF0000000001824788', 'scene': 'nc_register_h5', 'provider': 'tencent', 'provider_app_id': '191544327', 'bridge_name': 'spBridge', 'success_method': 'sliderCaptcha', 'cancel_method': 'dismiss', 'ttl_seconds': 300, 'max_message_bytes': 32768}

LIGHTWEIGHT_HTML='<!doctype html>\n<html lang="zh-CN">\n<head>\n<meta charset="utf-8">\n<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">\n<meta name="color-scheme" content="light dark">\n<title>安全验证</title>\n<style>\n:root{color-scheme:light dark;--bg:#f5f7fb;--card:#fff;--ink:#182337;--muted:#738097;--line:#e8edf5;--accent:#3977f6;--soft:#edf3ff;--danger:#c55a32}\n*{box-sizing:border-box}html,body{margin:0;min-height:100%;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif}body{background:var(--bg);color:var(--ink);font-size:15px;-webkit-text-size-adjust:100%}\nmain{min-height:100vh;min-height:100svh;display:flex;flex-direction:column;justify-content:center;align-items:center;padding:28px 24px max(28px,env(safe-area-inset-bottom));gap:22px}\n.card{width:100%;max-width:380px;text-align:center;background:var(--card);border:1px solid var(--line);border-radius:26px;padding:32px 24px 24px;box-shadow:0 12px 40px rgba(28,53,96,.04)}\n.emblem{margin:0 auto 22px;display:grid;place-items:center;width:72px;height:72px;border-radius:24px;background:var(--soft);color:var(--accent)}svg{width:36px;height:36px;display:block}\nh1{margin:0 0 10px;font-size:23px;line-height:1.4;font-weight:650;letter-spacing:.3px}.intro{margin:0 auto;color:var(--muted);font-size:14px;line-height:1.8;max-width:270px}\n.state{margin-top:26px;display:flex;align-items:center;justify-content:center;gap:9px;min-height:48px;padding:12px 10px;border-radius:14px;background:var(--bg);font-size:13px;line-height:1.6}\n.spinner{flex:none;width:16px;height:16px;border:2px solid var(--line);border-top-color:var(--accent);border-radius:50%;animation:spin .9s linear infinite}body[data-state="ready"] .spinner,body[data-state="success"] .spinner,body[data-state="error"] .spinner{display:none}body[data-state="error"] .state{color:var(--danger)}body[data-state="success"] .state{color:var(--accent)}\n#cancel{width:100%;min-height:44px;margin-top:12px;padding:10px 16px;border:0;border-radius:12px;background:transparent;color:var(--muted);font:inherit;font-size:14px;cursor:pointer;-webkit-tap-highlight-color:transparent}#cancel:active{background:var(--soft)}#cancel:focus-visible{outline:3px solid var(--accent);outline-offset:2px}\n.foot{margin:0;text-align:center;color:var(--muted);font-size:12px;line-height:1.8}.foot span{display:block}\n@keyframes spin{to{transform:rotate(360deg)}}@media(prefers-reduced-motion:reduce){.spinner{animation:none}}\n@media(prefers-color-scheme:dark){:root{--bg:#0d1420;--card:#172130;--ink:#edf3fe;--muted:#9aaac0;--line:#27364a;--accent:#85adff;--soft:#23344f;--danger:#ffb18d}.card{box-shadow:none}}\n@media(max-height:480px){main{padding:16px;gap:12px}.card{padding:20px}.emblem{width:52px;height:52px;border-radius:18px;margin-bottom:14px}.emblem svg{width:28px;height:28px}.state{margin-top:16px}h1{font-size:20px}}\n</style>\n</head>\n<body data-state="loading">\n<main>\n<section class="card" aria-labelledby="title">\n<div class="emblem" aria-hidden="true"><svg viewBox="0 0 40 40" fill="none"><path d="M20 4.5 32 9v10.5c0 7.1-5.2 12.2-12 16-6.8-3.8-12-8.9-12-16V9L20 4.5Z" stroke="currentColor" stroke-width="2.1" stroke-linejoin="round"/><path d="m14.2 19.6 4.1 4.1 7.6-8" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/></svg></div>\n<h1 id="title">完成安全验证</h1>\n<p class="intro">请按提示拖动滑块<br>验证完成后即可继续获取短信验证码</p>\n<div class="state"><span class="spinner" aria-hidden="true"></span><span id="status" role="status" aria-live="polite" aria-atomic="true">正在准备验证，请稍候…</span></div>\n<button id="cancel" type="button">取消并返回</button>\n</section>\n<p class="foot">验证过程需要网络连接</p>\n</main>\n<script>\n(function(){\'use strict\';\nvar nonce=window.__CHERY_SLIDER_NONCE__||\'__SDK_SLIDER_NONCE__\';\nvar status=document.getElementById(\'status\'),captcha=null,done=false;\nfunction state(mode,text){document.body.setAttribute(\'data-state\',mode);status.textContent=text;}\nfunction emit(method,data){if(done)return;done=true;clearTimeout(timer);var bridge=window.spBridge;if(!bridge||typeof bridge.postMessage!==\'function\'){state(\'error\',\'验证连接中断，请关闭后重试\');return;}bridge.postMessage(JSON.stringify({method:method,data:data||{},bridge_nonce:nonce}));}\nfunction fail(reason){state(\'error\',\'暂时无法完成验证，请返回后重试\');emit(\'sliderError\',{reason:reason});}\nvar timer=setTimeout(function(){fail(\'load_timeout\');},20000);\nif(!nonce||nonce===\'__SDK_SLIDER_NONCE__\'){clearTimeout(timer);state(\'error\',\'验证未能准备好，请返回后重试\');return;}\nfunction callback(res){if(done)return;if(res.ret===2){emit(\'dismiss\');return;}if(res.ret===0&&(res.errorCode===undefined||res.errorCode===0)&&typeof res.ticket===\'string\'&&res.ticket.length>0&&!/^(?:t|tr)error_/.test(res.ticket)&&typeof res.randstr===\'string\'&&res.randstr.length>0){state(\'success\',\'验证通过，正在返回…\');emit(\'sliderCaptcha\',{platform:4,ticket:res.ticket,randstr:res.randstr});}else{fail(\'verification_failed\');}}\nvar script=document.createElement(\'script\');script.src=\'https://turing.captcha.qcloud.com/TJCaptcha.js\';script.async=true;\nscript.onerror=function(){fail(\'script_load_failed\');};script.onload=function(){if(done)return;clearTimeout(timer);try{captcha=new TencentCaptcha(\'191544327\',callback,{needFeedBack:false});state(\'ready\',\'请在弹出的窗口中完成拼图\');captcha.show();}catch(error){fail(\'initialization_failed\');}};\ndocument.getElementById(\'cancel\').onclick=function(){emit(\'dismiss\');if(captcha)captcha.destroy();};\nwindow.addEventListener(\'pagehide\',function(){done=true;clearTimeout(timer);if(captcha)captcha.destroy();});\ndocument.head.appendChild(script);\n})();\n</script>\n</body>\n</html>\n'

class SliderVerificationError(ValueError):pass
class SliderSession:
    def __init__(self,phone,*,clock=time.monotonic):
        if not isinstance(phone,str) or re.fullmatch(r'[0-9]{11}',phone) is None:raise SliderVerificationError('Invalid phone')
        self._light_source=None;self._light_nonce=None;self._lock=threading.RLock();self._phone=phone;self._clock=clock;self._deadline=clock()+PROFILE['ttl_seconds'];self._status='pending';self._proof=None;self._id=secrets.token_urlsafe(24)
    def __repr__(self):return f'<SliderSession status={self.status}>'
    @property
    @_guard
    def status(self):
        if self._status in ('pending','verified') and self._clock()>=self._deadline:self._status='expired';self._proof=None
        return self._status
    @_guard
    def descriptor(self):
        return {'id':self._id,'url':PROFILE['page_url']+'?'+urlencode({'appkey':PROFILE['appkey'],'scene':PROFILE['scene']}),'bridge_name':PROFILE['bridge_name'],'status':self.status}
    @_guard
    def cancel(self):
        if self.status in ('pending','verified'):self._status='cancelled';self._proof=None
    @_guard
    def prepare_lightweight(self,source_url):
        if self.status!='pending' or self._light_source is not None:raise SliderVerificationError('Create a fresh slider session')
        native=('chery-captcha://local/slider.html','https://appassets.androidplatform.net/assets/chery_slider.html','resource://rawfile/chery_slider.html')
        loopback=isinstance(source_url,str) and re.fullmatch(r'http://127\.0\.0\.1:[1-9][0-9]{0,4}/chery_slider\.html',source_url)
        if source_url not in native and not loopback:raise SliderVerificationError('Invalid local page source')
        if loopback and not 1<=int(source_url.split(':')[2].split('/')[0])<=65535:raise SliderVerificationError('Invalid port')
        self._light_source=source_url;self._light_nonce=secrets.token_urlsafe(32)
        script='if(window.top===window&&location.href==='+json.dumps(source_url)+'){window.__CHERY_SLIDER_NONCE__='+json.dumps(self._light_nonce)+';}'
        return {'html':LIGHTWEIGHT_HTML.replace('__SDK_SLIDER_NONCE__',self._light_nonce,1),'source_url':source_url,'bootstrap_script':script}
    @_guard
    def accept_message(self,message,source_url):
        if self.status!='pending':raise SliderVerificationError('Challenge is not pending')
        try:
            source=urlsplit(source_url);expected=urlsplit(PROFILE['page_url'])
            if (source_url!=self._light_source) if self._light_source is not None else (source.scheme!=expected.scheme or source.hostname!=expected.hostname or source.port not in (None,443) or source.username is not None or source.password is not None or source.path!=expected.path):raise SliderVerificationError('Unexpected challenge source')
            if not isinstance(message,str) or len(message.encode())>PROFILE['max_message_bytes']:raise SliderVerificationError('Invalid message size')
            root=json.loads(message)
            if not isinstance(root,dict):raise SliderVerificationError('Invalid envelope')
            if self._light_source is not None and (not isinstance(root.get('bridge_nonce'),str) or not secrets.compare_digest(root['bridge_nonce'],self._light_nonce)):raise SliderVerificationError('Invalid bridge nonce')
            method=root.get('method')
            if self._light_source is not None and method=='sliderError':self.cancel();raise SliderVerificationError('Verification component failed')
            if method==PROFILE['cancel_method']:self.cancel();return 'cancelled'
            if method!=PROFILE['success_method']:return 'ignored'
            proof=root.get('data')
            if not isinstance(proof,dict) or type(proof.get('platform')) not in (int,float) or proof['platform']!=4:raise SliderVerificationError('Invalid slider result')
            for key,limit in [('ticket',16384),('randstr',1024)]:
                value=proof.get(key)
                if not isinstance(value,str) or not value or len(value.encode())>limit or any(ord(c)<33 or ord(c)==127 for c in value):raise SliderVerificationError('Invalid slider proof')
            if proof['ticket'].startswith(('terror_','trerror_')) or ('ret' in proof and (type(proof['ret']) not in (int,float) or proof['ret']!=0)) or ('errorCode' in proof and (type(proof['errorCode']) not in (int,float) or proof['errorCode']!=0)):raise SliderVerificationError('Slider did not complete')
            for key in ('appkey','scene'):
                if key in proof and proof[key]!=PROFILE[key]:raise SliderVerificationError('Slider context mismatch')
                proof[key]=PROFILE[key]
            encoded=json.dumps(proof,ensure_ascii=False,allow_nan=False)
            if len(encoded.encode())>PROFILE['max_message_bytes']:raise SliderVerificationError('Slider result too large')
            self._proof=json.loads(encoded);self._status='verified';return 'verified'
        except (ValueError,TypeError,KeyError,OverflowError):raise SliderVerificationError('Invalid slider message or source') from None
    @_guard
    def consume(self,phone):
        if phone!=self._phone or self.status!='verified' or self._proof is None:raise SliderVerificationError('Slider result is unavailable for this request')
        proof=self._proof;self._proof=None;self._status='consumed';return copy.deepcopy(proof)
