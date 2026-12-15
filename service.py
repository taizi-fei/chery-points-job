#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""奇瑞签到 · 官方SDK版（重构）。

- 密码登录一次，SDK 保存 session 并自动 refresh 保活
- 签到/分享/查积分：后台线程执行，API 立即返回，前端轮询结果（不假死）
- 详细日志：账号/积分/签到/分享每一步都写日志并显示在界面
"""
import json, os, sys, threading, time, traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(BASE, "vendor"))
from chery_vehicle_sdk import CheryClient
from chery_vehicle_sdk.errors import CheryError, AuthenticationError

DATA_DIR = os.environ.get("DATA_DIR", os.path.join(BASE, "data"))
SESSION_FILE = os.path.join(DATA_DIR, "session.json")
CONFIG_FILE = os.path.join(DATA_DIR, "config.json")
LOG_FILE = os.path.join(DATA_DIR, "service.log")
os.makedirs(DATA_DIR, exist_ok=True)


class FileStore:
    def __init__(self, path): self.path = path
    def load(self):
        try: return json.load(open(self.path, encoding="utf-8"))
        except Exception: return None
    def save(self, value):
        def reject(o):
            if isinstance(o, dict):
                if {"password", "passwd", "captcha", "verificationCode"} & o.keys():
                    raise ValueError("credentials must not be cached")
                for v in o.values(): reject(v)
            elif isinstance(o, list):
                for v in o: reject(v)
        reject(value)
        tmp = self.path + ".tmp"
        json.dump(value, open(tmp, "w", encoding="utf-8"), ensure_ascii=False)
        os.replace(tmp, self.path)
    def clear(self):
        try: os.remove(self.path)
        except Exception: pass


store = FileStore(SESSION_FILE)
_task = {"running": False, "output": "", "ok": None, "start": 0}   # 当前任务状态
_task_lock = threading.Lock()


def log(msg):
    line = "[%s] %s" % (time.strftime("%Y-%m-%d %H:%M:%S"), msg)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(line + "\n")
    with _task_lock:
        _task["output"] += line + "\n"


def notify(title, content):
    """Webhook 通知：自动识别飞书/钉钉/企微/通用(JSON title+body)格式。"""
    import urllib.request
    cfg = load_cfg()
    url = cfg.get("webhook_url", "").strip()
    if not url:
        return False
    wtype = cfg.get("webhook_type", "auto")
    # 根据 URL 自动判断类型
    if wtype == "auto":
        if "open.feishu.cn" in url or "feishu.cn" in url:
            wtype = "feishu"
        elif "oapi.dingtalk.com" in url:
            wtype = "dingtalk"
        elif "qyapi.weixin.qq.com" in url:
            wtype = "wecom"
        else:
            wtype = "generic"
    full = "%s\n\n%s" % (title, content)
    if wtype == "feishu":
        payload = {"msg_type": "text", "content": {"text": full}}
    elif wtype == "dingtalk":
        payload = {"msgtype": "text", "text": {"content": full}}
    elif wtype == "wecom":
        payload = {"msgtype": "text", "text": {"content": full}}
    else:  # generic：飞牛系统通知 / MagicPush 等通用格式
        payload = {"title": title, "body": content}
    try:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(url, data=data,
                                     headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=15) as r:
            resp = r.read().decode("utf-8", "replace")[:200]
        log("📢 Webhook 通知已发送（%s）: %s" % (wtype, resp[:100]))
        return True
    except Exception as e:
        log("⚠ Webhook 通知失败: %s" % str(e)[:150])
        return False


def load_cfg():
    c = {"schedule": "0 8,12 * * *", "enabled": True,
         "last_run": "", "last_result": "", "last_sign_date": "", "points": "",
         "phone": "", "password": "", "webhook_url": "", "webhook_type": "auto"}
    try: c.update(json.load(open(CONFIG_FILE, encoding="utf-8")))
    except Exception: pass
    return c


def save_cfg(c):
    json.dump(c, open(CONFIG_FILE, "w", encoding="utf-8"), ensure_ascii=False, indent=2)


def client():
    return CheryClient(store=store)


# ---------- 业务 ----------
def do_login(phone, password, save=True):
    """密码登录。save=True 时把账号密码保存到 config.json（供每日自动登录用）。"""
    c = client()
    c.login(phone, password)
    tok = c.session.app.get("accessToken", "")
    if save:
        cfg = load_cfg()
        cfg["phone"] = phone
        cfg["password"] = password
        save_cfg(cfg)
        log("✅ 登录成功，账号密码已保存（每日自动登录用），token=%s…" % tok[:4])
    else:
        log("✅ 登录成功，token=%s…" % tok[:4])
    return tok[:4]


def _ensure(c):
    """确保 token 有效，必要时 refresh。"""
    if c.session.app.get("expireAt"):
        from chery_vehicle_sdk.models import is_expired
        if is_expired(c.session.app.get("expireAt")):
            log("token 已过期，自动 refresh…")
            c.refresh_app_token()
            log("✅ refresh 成功，新 token=%s…" % c.session.app.get("accessToken", "")[:4])
    return True


def do_tasks(force=False):
    """后台执行：查积分 → 签到 → 分享，每步详细日志。"""
    with _task_lock:
        if _task["running"]:
            return False, "有任务正在执行中"
        _task.update({"running": True, "output": "", "ok": None, "start": time.time()})
    threading.Thread(target=_do_tasks_worker, args=(force,), daemon=True).start()
    return True, "任务已启动"


def _do_tasks_worker(force):
    ok_all = False
    try:
        cfg = load_cfg()
        phone = cfg.get("phone", "")
        password = cfg.get("password", "")
        c = client()

        # 【每日自动登录】每次签到前用账号密码重新登录，拿全新 token，
        # 彻底规避 token 过期 / refreshToken 一次性轮换导致的 401。
        if phone and password:
            masked_phone = phone[:3] + "****" + phone[-4:]
            log("🔑 使用保存的账号每日重新登录（%s）..." % masked_phone)
            try:
                # SDK 的 login 会复用固定 deviceId，并自动保存新 token/refreshToken
                c.login(phone, password)
                log("✅ 每日登录成功，全新 token=%s…" % c.session.app.get("accessToken", "")[:4])
            except Exception as e:
                log("❌ 自动登录失败: %s" % str(e)[:150])
                with _task_lock:
                    _task["running"] = False
                    _task["ok"] = False
                return
        elif not c.restore():
            log("❌ 未配置账号密码，也未登录，请先在界面输入手机号+密码")
            with _task_lock:
                _task["running"] = False
            return
        else:
            log("⚠ 未保存账号密码，沿用当前会话（可能过期）")

        log("—— 开始执行任务 ——")
        _ensure(c)
        # 1. 查资料 + 积分
        try:
            data = c._app("web/user/current/details", method="GET")
            name = (data or {}).get("displayName", "")
            pts = ((data or {}).get("pointAccount") or {}).get("payableBalance")
            log("👤 账号: %s" % name)
            log("💰 当前积分: %s" % pts)
            with _task_lock:
                cfg = load_cfg(); cfg["points"] = str(pts); save_cfg(cfg)
        except Exception as e:
            log("⚠ 查积分失败: %s" % str(e)[:150])

        # 2. 签到
        try:
            d = c._app("web/event/trigger", {"eventCode": "SJ10002"})
            log("✅ 签到成功: %s" % (d if d is not None else "(服务已处理)"))
            sign_ok = True
        except AuthenticationError:
            log("签到遇 401，refresh 后重试…")
            try:
                c.refresh_app_token()
                c._app("web/event/trigger", {"eventCode": "SJ10002"})
                log("✅ 签到成功（续期后）")
                sign_ok = True
            except Exception as e:
                log("❌ 签到失败（续期后）: %s" % str(e)[:150]); sign_ok = False
        except Exception as e:
            log("❌ 签到失败: %s" % str(e)[:150]); sign_ok = False

        # 3. 分享（取文章 → 分享×2 → 领奖）
        share_ok = False
        try:
            arts_data = c._app("web/community/recommend/contents", method="GET",
                               query={"pageNo": 1, "pageSize": 10})
            # SDK 的 _app 返回的是 data 字段；可能是 list 或 {"data":[...]}，都兼容
            if isinstance(arts_data, list):
                arts = arts_data
            elif isinstance(arts_data, dict):
                arts = arts_data.get("data", [])
                if isinstance(arts, dict):
                    arts = arts.get("data", [])
            else:
                arts = []
            log("📄 获取到推荐文章 %d 篇" % len(arts))
            shared = 0
            for a in arts[:2]:
                # 文章 id 可能在 a.content.id 或 a.id
                cid = (a.get("content") or {}).get("id") if isinstance(a, dict) else None
                aid = str(cid or (a.get("id", "") if isinstance(a, dict) else ""))
                if not aid:
                    log("⚠ 跳过无 id 的文章项: %s" % str(a)[:60])
                    continue
                try:
                    c._app("web/community/contents/%s/share" % aid, {"contentId": aid})
                    c._app("web/event/trigger", {"eventCode": "SJ10003"})
                    shared += 1
                    log("✅ 分享成功: 文章 %s" % aid)
                except Exception as e:
                    log("⚠ 分享文章 %s 失败: %s" % (aid, str(e)[:100]))
                time.sleep(1)
            share_ok = shared > 0
            log("📤 分享完成: %d/2" % shared)
        except Exception as e:
            log("⚠ 分享环节失败: %s | 原始数据: %s" % (str(e)[:150], str(arts_data)[:100] if 'arts_data' in dir() else '无'))

        # 4. 再查积分（看变化）
        try:
            data = c._app("web/user/current/details", method="GET")
            pts = ((data or {}).get("pointAccount") or {}).get("payableBalance")
            log("💰 完成后积分: %s" % pts)
            with _task_lock:
                cfg = load_cfg(); cfg["points"] = str(pts); save_cfg(cfg)
        except Exception:
            pass

        ok_all = sign_ok
        result_text = ("成功" if ok_all else "失败") + ("，分享OK" if share_ok else "")
        log("—— 任务结束（签到%s） ——" % result_text)
        with _task_lock:
            cfg = load_cfg()
            cfg["last_run"] = time.strftime("%Y-%m-%d %H:%M:%S")
            cfg["last_result"] = result_text
            if ok_all:
                cfg["last_sign_date"] = time.strftime("%Y-%m-%d")
            save_cfg(cfg)
        # 推送通知
        notify("奇瑞签到 %s" % ("✅成功" if ok_all else "❌失败"),
               "结果: %s\n积分: %s\n时间: %s" % (
                   result_text, cfg.get("points", "-"), time.strftime("%Y-%m-%d %H:%M:%S")))
    except Exception as e:
        log("❌ 任务异常: %s" % str(e)[:200])
        log(traceback.format_exc()[-500:])
        ok_all = False
    finally:
        with _task_lock:
            _task["running"] = False
            _task["ok"] = ok_all


def cron_match(expr, tm):
    try:
        p = expr.split(); mi, ho, dm, mo, dw = p[:5]
        def m(f, v, lo, hi):
            if f == "*": return True
            if f.startswith("*/"): return (v-lo) % int(f[2:]) == 0
            for s in f.split(","):
                if "-" in s:
                    a,b = s.split("-",1)
                    if lo<=int(a)<=v<=int(b)<=hi: return True
                elif int(s)==v: return True
            return False
        return (m(mi,tm.tm_min,0,59) and m(ho,tm.tm_hour,0,23) and m(dm,tm.tm_mday,1,31)
                and m(mo,tm.tm_mon,1,12) and m(dw,(tm.tm_wday+1)%7,0,6))
    except Exception: return False


def scheduler():
    last = None
    while True:
        try:
            cur = time.strftime("%Y%m%d%H%M")
            if cur != last:
                last = cur
                cfg = load_cfg()
                if cfg.get("enabled") and cron_match(cfg.get("schedule",""), time.localtime()):
                    log("⏰ 定时触发")
                    do_tasks()
        except Exception as e:
            log("调度异常: %s" % e)
        time.sleep(20)


class H(BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def _send(self,code,obj):
        b=json.dumps(obj,ensure_ascii=False).encode()
        self.send_response(code); self.send_header("Content-Type","application/json; charset=utf-8")
        self.send_header("Content-Length",str(len(b))); self.end_headers(); self.wfile.write(b)
    def _path(self):
        return urlsplit(self.path).path or "/"
    def do_GET(self):
        p=self._path()
        if p in ("/","/index.html"):
            try:
                b=open(os.path.join(BASE,"html","index.html"),"rb").read()
                self.send_response(200); self.send_header("Content-Type","text/html; charset=utf-8")
                self.send_header("Content-Length",str(len(b))); self.end_headers(); self.wfile.write(b)
            except Exception as e: self._send(500,{"error":str(e)})
        elif p=="/api/status":
            s=store.load() or {}; app=s.get("app",{}); tok=app.get("accessToken","")
            cfg=load_cfg()
            with _task_lock:
                task={"running":_task["running"],"ok":_task["ok"]}
            saved_phone = cfg.get("phone", "")
            self._send(200,{
                "logged_in":bool(tok), "token4":tok[:4]+"…" if tok else "",
                "has_refresh":bool(app.get("refreshToken")),
                "device_id":(s.get("device_id") or "")[:8],
                "account_saved":bool(cfg.get("phone") and cfg.get("password")),
                "saved_phone":(saved_phone[:3]+"****"+saved_phone[-4:]) if saved_phone else "",
                "webhook_set":bool(cfg.get("webhook_url")),
                "webhook_url":cfg.get("webhook_url",""),
                "webhook_type":cfg.get("webhook_type","auto"),
                "points":cfg.get("points",""), "schedule":cfg.get("schedule"),
                "enabled":cfg.get("enabled"), "last_run":cfg.get("last_run"),
                "last_result":cfg.get("last_result"), "task":task,
            })
        elif p=="/api/log":
            try: lines=open(LOG_FILE,encoding="utf-8").readlines()[-300:]
            except Exception: lines=[]
            self._send(200,{"lines":lines})
        else: self._send(404,{"error":"not found"})
    def do_POST(self):
        p=self._path()
        try: data=json.loads(self.rfile.read(int(self.headers.get("Content-Length","0"))) or b"{}")
        except Exception: data={}
        try:
            if p=="/api/login":
                phone=str(data.get("phone","")).strip(); password=str(data.get("password","")).strip()
                if len(phone)!=11 or not phone.isdigit(): self._send(200,{"ok":False,"msg":"手机号不正确"});return
                if not password: self._send(200,{"ok":False,"msg":"请输入奇瑞App登录密码"});return
                t4=do_login(phone,password)
                self._send(200,{"ok":True,"msg":"登录成功，账号密码已保存，每天自动重新登录","token4":t4})
            elif p=="/api/signin":
                force=bool(data.get("force"))
                log("🖱 点击「%s」" % ("强制重签" if force else "立即签到"))
                ok,msg=do_tasks(force=force)
                self._send(200,{"ok":ok,"output":msg})
            elif p=="/api/config":
                cfg=load_cfg()
                old=(cfg.get("schedule"),cfg.get("enabled"))
                if "schedule" in data: cfg["schedule"]=str(data["schedule"]).strip()
                if "enabled" in data: cfg["enabled"]=bool(data["enabled"])
                save_cfg(cfg)
                log("💾 保存定时设置: cron=%s，启用=%s（原: %s / %s）" %
                    (cfg.get("schedule"), cfg.get("enabled"), old[0], old[1]))
                self._send(200,{"ok":True})
            elif p=="/api/logout":
                store.clear(); log("🚪 已退出登录（会话已清除）"); self._send(200,{"ok":True})
            elif p=="/api/log/clear":
                open(LOG_FILE,"w").close()
                log("🗑 日志已清空")
                self._send(200,{"ok":True})
            elif p=="/api/ui-log":
                log("🖱 点击「%s」" % str(data.get("action","按钮")))
                self._send(200,{"ok":True})
            elif p=="/api/webhook":
                cfg=load_cfg()
                cfg["webhook_url"]=str(data.get("webhook_url","")).strip()
                cfg["webhook_type"]=str(data.get("webhook_type","auto")).strip() or "auto"
                save_cfg(cfg)
                log("💾 Webhook 已%s（类型:%s）" % (
                    "配置" if cfg["webhook_url"] else "清空", cfg["webhook_type"]))
                self._send(200,{"ok":True})
            elif p=="/api/webhook/test":
                cfg=load_cfg()
                if not cfg.get("webhook_url"):
                    self._send(200,{"ok":False,"msg":"请先填写 Webhook 地址"}); return
                log("🖱 点击「测试通知」")
                ok=notify("奇瑞签到 🧪 测试", "这是一条测试通知，收到即配置成功。")
                self._send(200,{"ok":ok,"msg":"测试通知已发送" if ok else "发送失败，请看日志"})
            else: self._send(404,{"error":"not found"})
        except Exception as e:
            self._send(200,{"ok":False,"msg":str(e)[:250]})

def main():
    threading.Thread(target=scheduler,daemon=True).start()
    s=ThreadingHTTPServer(("0.0.0.0",int(os.environ.get("PORT","5099"))),H)
    log("奇瑞签到 SDK版 启动 :5099")
    s.serve_forever()

if __name__=="__main__": main()
