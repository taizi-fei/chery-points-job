import base64
import hashlib
import hmac
import json
import secrets
import string
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.padding import PKCS7


def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def aes_cbc(plaintext, key, iv):
    padder = PKCS7(128).padder()
    data = padder.update(plaintext) + padder.finalize()
    encryptor = Cipher(algorithms.AES(key), modes.CBC(iv)).encryptor()
    return encryptor.update(data) + encryptor.finalize()


def app_encrypt(text, key, iv=None):
    iv = secrets.token_bytes(16) if iv is None else iv
    return base64.b64encode(iv + aes_cbc(text.encode("utf-8"), key, iv)).decode("ascii").replace("+", "-")


def login_password(password, random_key, iv):
    return base64.b64encode(aes_cbc((password + "|" + random_key).encode("utf-8"),
                                   random_key.encode("utf-8"), iv.encode("utf-8"))).decode("ascii")


def primitive(value):
    return value if isinstance(value, str) else compact(value)


def canonical_body(value):
    """Match the APK's recursive NTSP builder, including arrays without separators."""
    text = ""
    for key in sorted(value):
        item = value[key]
        if isinstance(item, dict):
            text += key + "=" + canonical_body(item) + "&"
        elif isinstance(item, list):
            text += key + "="
            for entry in item:
                if isinstance(entry, dict):
                    text += canonical_body(entry)
                    if text.endswith("&"):
                        text = text[:-1]
                elif isinstance(entry, list):
                    raise ValueError("Nested arrays have no supported NTSP canonicalization")
                else:
                    text += primitive(entry)
            text += "&"
        else:
            text += key + "=" + primitive(item) + "&"
    return text


def ntsp_sign(body, secret, nonce, timestamp, brand="chery"):
    message = canonical_body(body) + f"secretKey={secret}&nonce={nonce}&timestamp={timestamp}&x-App-Id={brand}"
    digest = hmac.new(secret.encode("utf-8"), message.encode("utf-8"), hashlib.sha256).digest()
    return base64.b64encode(digest).decode("ascii").upper()


def random_nonce():
    return "".join(secrets.choice(string.ascii_letters + string.digits) for _ in range(32))
