"""QQ 1.0.11 Android-compatible login wire format; no vehicle commands."""
import base64
import hashlib
import re
import time
import uuid
from .crypto import aes_cbc

BASE = "https://qq-app.mychery.com"
IMAGE_PATH = "/iapp/user/generateValidateCode"
SMS_PATH = "/iapp/user/sms/send/withImage"
LOGIN_PATH = "/iapp/user/loginWithBody2"
# Fixed client interoperability constants recovered from the shipped QQ app.
_KEY = base64.b64decode("nikj4liDc4IWcEpxphgq6A==")
_IV = base64.b64decode("vnSIJRf1/meurpKBZZcddA==")
_SIGNING_KEY = "2ae4aaf29c920987e3b8a82a635e3cf96b4bf9115fd510fc8439735d66a5ed40"


def encrypt_field(value):
    return base64.b64encode(aes_cbc(value.encode("utf-8"), _KEY, _IV)).decode("ascii") if value else value


def phone(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{11}", value):
        raise ValueError("Expected an 11-digit mobile number")
    return value


def image_body(number):
    return {"phone": encrypt_field(phone(number)), "smsType": 3}


def sms_body(number, image_code):
    phone(number)
    if not isinstance(image_code, str) or not image_code.strip() or len(image_code) > 32 or any(ord(c) < 32 or ord(c) == 127 for c in image_code):
        raise ValueError("Enter the image challenge manually")
    return {"phone": encrypt_field(number), "type": 3, "imageCode": image_code}


def login_body(number, code):
    phone(number)
    if not isinstance(code, str) or not re.fullmatch(r"[0-9]{4,8}", code):
        raise ValueError("Expected a numeric SMS verification code")
    return {"account": encrypt_field(number), "code": encrypt_field(code), "loginType": "1"}


def headers(path, body, device_id, *, timestamp=None, nonce=None):
    if not isinstance(device_id, str) or not device_id.strip() or any(ord(c) < 32 or ord(c) == 127 for c in device_id):
        raise ValueError("Invalid local device ID")
    timestamp = timestamp or str(int(time.time() * 1000))
    nonce = nonce or uuid.uuid4().hex[:10]
    params = {**body, "device-id": device_id, "timestamp": timestamp, "nonce": nonce}
    canonical = "&".join(k + "=" + str(params[k]) for k in sorted(params)) + "&key=" + _SIGNING_KEY
    return {
        "device-id": device_id, "timestamp": timestamp, "nonce": nonce,
        "sign": hashlib.md5(canonical.encode("utf-8")).hexdigest().upper(), "url": path,
        "app-brand": "QQ", "TENANT-ID": "100001", "platform": "7", "app-v": "1.0.11",
        "firstRegisterPlatform": "APP", "Accept-Language": "zh_CN", "channel": "",
        "dev-model": "CheryVehicleSDK", "brand": "generic", "manufacturer": "generic",
        "Time-Zone": "Asia/Shanghai", "tlogTraceId": uuid.uuid4().hex,
        "Content-Type": "application/json",
    }
