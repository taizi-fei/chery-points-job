#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GitHub Actions / 命令行签到脚本。

用环境变量登录并签到：
  CHERY_PHONE       手机号
  CHERY_PASSWORD    密码（仅首次登录用，用于换取 token）
  CHERY_DEVICE_ID   固定设备 UUID（保持一致，避免被踢）
  CHERY_SESSION     （可选）上次保存的 session JSON，用于免密码续期

登录态会打印到 stdout 的 SESSION_BEGIN/SESSION_END 之间，供 Actions 保存为 artifact。
"""
import json
import os
import sys
import time

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(BASE), "vendor"))

from chery_vehicle_sdk import CheryClient
from chery_vehicle_sdk.models import Session, is_expired
from chery_vehicle_sdk.errors import AuthenticationError, CheryError


class MemoryStore:
    def __init__(self):
        self.value = None
    def load(self):
        return self.value
    def save(self, v):
        self.value = v
    def clear(self):
        self.value = None


def log(m):
    print("[%s] %s" % (time.strftime("%Y-%m-%d %H:%M:%S"), m), flush=True)


def main():
    phone = os.environ.get("CHERY_PHONE", "").strip()
    password = os.environ.get("CHERY_PASSWORD", "").strip()
    device_id = os.environ.get("CHERY_DEVICE_ID", "").strip()
    session_json = os.environ.get("CHERY_SESSION", "").strip()

    store = MemoryStore()
    c = CheryClient(store=store)

    # 优先用已有 session（免密码）
    if session_json:
        try:
            store.value = json.loads(session_json)
            if c.restore():
                log("从会话恢复成功（免密码）")
                if device_id and c.session.device_id:
                    pass
                if is_expired(c.session.app.get("expireAt")):
                    log("token 过期，自动 refresh…")
                    c.refresh_app_token()
                    log("refresh 成功")
        except Exception as e:
            log("会话恢复失败，改用密码登录: %s" % str(e)[:120])
            store.clear()
            c = CheryClient(store=store)

    if not c.session.app.get("accessToken"):
        if not phone or not password:
            log("❌ 缺少 CHERY_PHONE / CHERY_PASSWORD（首次运行必须提供）")
            sys.exit(1)
        log("密码登录中…")
        if device_id:
            c.session = Session(phone=phone, device_id=device_id)
        c.login(phone, password)
        log("✅ 登录成功 token=%s…" % c.session.app.get("accessToken", "")[:4])

    # 查积分
    try:
        data = c._app("web/user/current/details", method="GET") or {}
        log("👤 账号: %s" % data.get("displayName", ""))
        log("💰 当前积分: %s" % ((data.get("pointAccount") or {}).get("payableBalance")))
    except Exception as e:
        log("⚠ 查积分失败: %s" % str(e)[:120])

    # 签到
    sign_ok = False
    try:
        c._app("web/event/trigger", {"eventCode": "SJ10002"})
        sign_ok = True
        log("✅ 签到成功")
    except AuthenticationError:
        log("签到 401，refresh 后重试…")
        c.refresh_app_token()
        c._app("web/event/trigger", {"eventCode": "SJ10002"})
        sign_ok = True
        log("✅ 签到成功（续期后）")
    except CheryError as e:
        log("❌ 签到失败: %s" % str(e)[:150])

    # 分享
    try:
        arts_data = c._app("web/community/recommend/contents", method="GET",
                           query={"pageNo": 1, "pageSize": 10})
        if isinstance(arts_data, list):
            arts = arts_data
        elif isinstance(arts_data, dict):
            arts = arts_data.get("data", [])
            if isinstance(arts, dict):
                arts = arts.get("data", [])
        else:
            arts = []
        log("📄 推荐文章 %d 篇" % len(arts))
        shared = 0
        for a in arts[:2]:
            cid = (a.get("content") or {}).get("id") if isinstance(a, dict) else None
            aid = str(cid or (a.get("id", "") if isinstance(a, dict) else ""))
            if not aid:
                continue
            try:
                c._app("web/community/contents/%s/share" % aid, {"contentId": aid})
                c._app("web/event/trigger", {"eventCode": "SJ10003"})
                shared += 1
                log("✅ 分享成功: %s" % aid)
            except Exception as e:
                log("⚠ 分享 %s 失败: %s" % (aid, str(e)[:100]))
            time.sleep(1)
        log("📤 分享完成 %d/2" % shared)
    except Exception as e:
        log("⚠ 分享环节失败: %s" % str(e)[:150])

    # 再查积分
    try:
        data = c._app("web/user/current/details", method="GET") or {}
        log("💰 完成后积分: %s" % ((data.get("pointAccount") or {}).get("payableBalance")))
    except Exception:
        pass

    # 输出 session 供 Actions 缓存
    print("SESSION_BEGIN")
    try:
        print(json.dumps(c.session.to_cache(), ensure_ascii=False))
    except Exception as e:
        print("{}")
    print("SESSION_END")

    log("—— 完成（签到%s）——" % ("成功" if sign_ok else "失败"))
    sys.exit(0 if sign_ok else 1)


if __name__ == "__main__":
    main()
