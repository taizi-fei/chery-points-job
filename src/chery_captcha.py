#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""奇瑞短信登录的滑块 proof 求解器。

移植自 q10283245/chery-cloud-sdk 的 protocol_captcha.py + captcha_runtime.py，
只保留 chery-auto-task 发短信所需的 solve_proof()/CaptchaSolver 接口。

流程：GET 挑战 -> 两图定位拼图 -> 隔离 node:vm 执行官方 TDC -> POST 验证
     -> 返回 {"platform":4,"ticket":...,"randstr":...,"appkey":...,"scene":...}

依赖: requests numpy pillow ; Node.js >= 22 (提供 node:vm)。
"""
import base64
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from urllib.parse import urljoin, urlsplit

import requests

PROVIDER = "https://turing.captcha.qcloud.com"
AID = "191544327"
APPKEY = "FFFF0000000001824788"
SCENE = "nc_register_h5"
ALLOWED = {
    "init": "/cap_union_prehandle",
    "image": "/cap_union_new_getcapbysig",
    "script": "/tdc.js",
    "verify": "/cap_union_new_verify",
}
_HERE = os.path.dirname(os.path.abspath(__file__))
# 兼容两种部署：与脚本同目录，或仓库根目录（src/ 的上一级）。
WORKER = os.path.join(_HERE, "captcha_worker.cjs")
if not os.path.exists(WORKER):
    WORKER = os.path.join(_HERE, "..", "captcha_worker.cjs")


class CaptchaUnresolved(Exception):
    pass


def _validate_proof(value):
    if not isinstance(value, dict) or value.get("platform") != 4:
        raise CaptchaUnresolved("invalid proof platform")
    for key, limit in (("ticket", 16384), ("randstr", 1024)):
        text = value.get(key)
        if not isinstance(text, str) or not text or len(text.encode()) > limit \
                or any(ord(c) < 33 or ord(c) == 127 for c in text):
            raise CaptchaUnresolved("invalid proof " + key)
    if value["ticket"].startswith(("terror_", "trerror_")):
        raise CaptchaUnresolved("captcha fallback ticket")
    for key in ("ret", "errorCode"):
        if key in value and value[key] not in (0, 0.0):
            raise CaptchaUnresolved("captcha verification failed")
    value["appkey"] = APPKEY
    value["scene"] = SCENE
    if len(json.dumps(value, allow_nan=False).encode()) > 32768:
        raise CaptchaUnresolved("proof too large")
    return value


class CaptchaSolver:
    """逆向滑块求解器，solve(phone) 返回可由 SDK 短信接口使用的 proof dict。"""

    def __init__(self, *, timeout=20, max_challenges=2, http=None, clock=time.monotonic):
        if not 1 <= timeout <= 60 or max_challenges not in (1, 2):
            raise ValueError("invalid solver bounds")
        try:
            import numpy as np
            from PIL import Image
        except ImportError:
            raise CaptchaUnresolved("pip install numpy pillow") from None
        self._np, self._Image = np, Image
        self._http = http or requests.Session()
        if http is None:
            self._http.trust_env = False
        self._timeout = timeout
        self._max_challenges = max_challenges
        self._clock = clock

    @staticmethod
    def _url(path, kind):
        u = urlsplit(urljoin(PROVIDER, path))
        if u.scheme != "https" or u.hostname != "turing.captcha.qcloud.com" \
                or u.port not in (None, 443) or u.username or u.fragment \
                or u.path != ALLOWED[kind]:
            raise CaptchaUnresolved("unexpected captcha resource")
        return u.geturl()

    def _remaining(self, deadline):
        n = deadline - self._clock()
        if n <= 0:
            raise CaptchaUnresolved("captcha timeout")
        return max(0.01, n)

    def _request(self, method, path, kind, deadline, **kwargs):
        r = None
        try:
            r = self._http.request(method, self._url(path, kind),
                                   timeout=min(15, self._remaining(deadline)),
                                   allow_redirects=False, stream=True, **kwargs)
            if r.status_code != 200:
                raise CaptchaUnresolved("captcha provider HTTP %s" % r.status_code)
            data = bytearray()
            for chunk in r.iter_content(16384):
                self._remaining(deadline)
                data.extend(chunk)
                if len(data) > 2000000:
                    raise CaptchaUnresolved("captcha resource too large")
            return bytes(data)
        except requests.RequestException:
            raise CaptchaUnresolved("captcha provider unavailable; no retry") from None
        finally:
            if r is not None:
                r.close()

    def _pixels(self, raw, mode):
        try:
            image = self._Image.open(io.BytesIO(raw))
            # 奇瑞/腾讯可能在 PNG 与 JPEG 之间切换背景图；两种都接受。
            if image.format not in ("PNG", "JPEG") \
                    or image.width * image.height > 4000000 \
                    or max(image.size) > 4096:
                raise CaptchaUnresolved("unsupported image bounds")
            return image.convert(mode)
        except CaptchaUnresolved:
            raise
        except Exception:
            raise CaptchaUnresolved("invalid captcha image") from None

    def _locate(self, bg_raw, sprite_raw, dyn, deadline):
        np = self._np
        bg = np.asarray(self._pixels(bg_raw, "RGB"), dtype=np.float32)
        sprite = self._pixels(sprite_raw, "RGBA")
        cfg = dyn.get("bg_elem_cfg", {})
        elements = [e for e in dyn.get("fg_elem_list", [])
                    if e.get("move_cfg", {}).get("data_type") == ["DynAnswerType_POS"]]
        if cfg.get("sprite_pos") != [0, 0] \
                or cfg.get("size_2d", [None])[0] != bg.shape[1] or len(elements) != 1:
            raise CaptchaUnresolved("unsupported captcha layout")
        e = elements[0]
        try:
            sx, sy = e["sprite_pos"]
            w, h = e["size_2d"]
            initial_x, y = e["init_pos"]
            ident = e["id"]
            move = e["move_cfg"]
            if any(type(v) is not int for v in (sx, sy, w, h, initial_x, y, ident)) \
                    or w < 4 or h < 4 or max(w, h) > 512 \
                    or min(sx, sy, initial_x, y) < 0 or sx + w > sprite.width \
                    or sy + h > sprite.height or y + h > bg.shape[0] \
                    or move.get("move_factor") != [1, 0]:
                raise ValueError()
            limits = re.fullmatch(r"x>=([0-9]+)&&x<=([0-9]+)", move.get("track_limit", ""))
            if limits is None:
                raise ValueError()
            lo = max(initial_x, int(limits[1]))
            hi = min(bg.shape[1] - w, int(limits[2]))
            if lo > hi:
                raise ValueError()
        except (ValueError, TypeError, KeyError):
            raise CaptchaUnresolved("unsupported captcha movement") from None
        piece = np.asarray(sprite.crop((sx, sy, sx + w, sy + h)), dtype=np.float32)
        mask = piece[:, :, 3] > 250
        for _ in range(2):
            mask = mask & np.roll(mask, 1, 0) & np.roll(mask, -1, 0) \
                & np.roll(mask, 1, 1) & np.roll(mask, -1, 1)
        if mask.sum() < 16:
            raise CaptchaUnresolved("captcha image candidate unresolved")
        a = piece[:, :, :3].mean(2)[mask]
        a = a - a.mean()
        norm = np.linalg.norm(a)
        scores = []
        if norm < 1:
            raise CaptchaUnresolved("captcha image candidate unresolved")
        gray = bg.mean(2)
        for x in range(lo, hi + 1):
            if x % 32 == 0:
                self._remaining(deadline)
            b = gray[y:y + h, x:x + w][mask]
            b = b - b.mean()
            den = norm * np.linalg.norm(b)
            score = float(np.dot(a, b) / den) if den else -1
            scores.append((score, x))
        scores.sort(reverse=True)
        best = scores[0]
        other = next((v for v in scores if abs(v[1] - best[1]) > 10), (-1, 0))
        if best[0] < 0.65 or best[0] - other[0] < 0.15:
            raise CaptchaUnresolved("captcha image candidate unresolved")
        return [{"elem_id": ident, "type": "DynAnswerType_POS",
                 "data": str(best[1]) + "," + str(y)}]

    def _workload(self, cfg, deadline):
        if not cfg:
            return {}
        prefix, target = cfg.get("prefix"), cfg.get("md5")
        if not isinstance(prefix, str) or not prefix or len(prefix) > 4096 \
                or not isinstance(target, str) or re.fullmatch("[0-9a-f]{32}", target) is None:
            raise CaptchaUnresolved("invalid workload configuration")
        started = self._clock()
        for number in range(200000):
            if number % 256 == 0:
                self._remaining(deadline)
                if self._clock() - started > 1:
                    break
            answer = prefix + str(number)
            if hashlib.md5(answer.encode("utf-8")).hexdigest() == target:
                return {"pow_answer": answer,
                        "pow_calc_time": max(0, round((self._clock() - started) * 1000))}
        raise CaptchaUnresolved("captcha workload bounds exceeded")

    def _run_script(self, script, deadline):
        node = os.environ.get("NODE_BIN") or "node"
        payload = json.dumps({"script": script})
        try:
            r = subprocess.run([node, "--no-addons", "--max-old-space-size=96", WORKER],
                               input=payload, text=True, capture_output=True,
                               timeout=min(5, self._remaining(deadline)),
                               env={"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "TZ": "UTC"})
        except (OSError, subprocess.TimeoutExpired):
            raise CaptchaUnresolved("captcha runtime unavailable") from None
        if r.returncode != 0:
            raise CaptchaUnresolved("captcha runtime failed: %s" % r.stderr[-200:])
        try:
            value = json.loads(r.stdout)
        except (ValueError, TypeError):
            raise CaptchaUnresolved("invalid captcha runtime result") from None
        if not isinstance(value, dict) \
                or not all(isinstance(value.get(k), str) and value[k]
                           for k in ("collect", "eks")) \
                or type(value.get("tlg")) is not int \
                or value["tlg"] != len(value["collect"].encode("utf-16-le")) // 2:
            raise CaptchaUnresolved("invalid captcha runtime parameters")
        return value

    def solve_proof(self):
        deadline = self._clock() + self._timeout
        for attempt in range(self._max_challenges):
            params = {
                "aid": AID, "protocol": "https", "accver": "1", "showtype": "popup",
                "ua": base64.b64encode(self._http.headers.get(
                    "User-Agent", "CheryProtocolClient").encode()).decode(),
                "noheader": "1", "fb": "0", "clientype": "2", "lang": "zh-cn",
                "entry_url": "http://127.0.0.1/chery-captcha", "callback": "sdkChallenge",
            }
            raw = self._request("GET", "/cap_union_prehandle", "init",
                                deadline, params=params).decode("utf-8")
            match = re.fullmatch(r"sdkChallenge\((.*)\);?", raw.strip(), re.S)
            p = json.loads(match.group(1) if match else raw)
            if p.get("state") != 1:
                raise CaptchaUnresolved("unexpected captcha initialization result")
            dyn = p["data"]["dyn_show_info"]
            cfg = p["data"]["comm_captcha_cfg"]
            bg = self._request("GET", dyn["bg_elem_cfg"]["img_url"], "image", deadline)
            sprite = self._request("GET", dyn["sprite_url"], "image", deadline)
            try:
                ans = self._locate(bg, sprite, dyn, deadline)
            except CaptchaUnresolved as exc:
                if str(exc) == "captcha image candidate unresolved" \
                        and attempt + 1 < self._max_challenges:
                    continue
                raise
            script = self._request("GET", cfg["tdc_path"], "script", deadline,
                                   params={"appid": AID}).decode("utf-8")
            fields = self._run_script(script, deadline)
            fields.update(sess=p["sess"], ans=json.dumps(ans, separators=(",", ":")))
            if not fields.get("tkid"):
                fields.pop("tkid", None)
            fields.update(self._workload(cfg.get("pow_cfg"), deadline))
            raw = self._request("POST", "/cap_union_new_verify", "verify",
                                deadline, data=fields)
            result = json.loads(raw)
            if str(result.get("errorCode")) != "0":
                raise CaptchaUnresolved("captcha verification rejected")
            return _validate_proof({"platform": 4, "ticket": result.get("ticket"),
                                    "randstr": result.get("randstr")})
        raise CaptchaUnresolved("captcha image candidate unresolved")

    def solve(self, phone):
        """兼容 chery-cloud-sdk 的 CaptchaSolver.solve 接口；返回 proof dict。"""
        if not isinstance(phone, str) or re.fullmatch(r"[0-9]{11}", phone) is None:
            raise ValueError("invalid phone")
        return self.solve_proof()


if __name__ == "__main__":
    solver = CaptchaSolver()
    print(json.dumps(solver.solve_proof(), ensure_ascii=False))
