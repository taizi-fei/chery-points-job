import base64
import json
import os
import secrets
import sys
import tempfile
from pathlib import Path
from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
from .models import Session
from .errors import AuthenticationError


def reject_passwords(value):
    if isinstance(value, dict):
        if {"password", "passwd", "captcha", "verificationCode"} & value.keys():
            raise ValueError("Passwords and verification codes must not be cached")
        for item in value.values():
            reject_passwords(item)
    elif isinstance(value, list):
        for item in value:
            reject_passwords(item)


class MemoryStore:
    def __init__(self):
        self.value = None

    def load(self):
        return None if self.value is None else json.loads(json.dumps(self.value))

    def save(self, value):
        reject_passwords(value)
        self.value = json.loads(json.dumps(value))

    def clear(self):
        self.value = None


class MacOSKeychainStore:
    def __init__(self, service="local.chery.vehicle.sdk.v1"):
        if sys.platform != "darwin":
            raise OSError("MacOSKeychainStore requires macOS; use EncryptedFileStore or MemoryStore")
        from . import _macos_cache
        self.backend = _macos_cache
        self.service = service

    def load(self):
        return self.backend.load(self.service)

    def save(self, value):
        reject_passwords(value)
        self.backend.store(value, self.service)

    def clear(self):
        self.backend.clear(self.service)


class EncryptedFileStore:
    """Portable authenticated encrypted session file. Passphrase is never written to disk."""
    def __init__(self, path, passphrase):
        if not passphrase:
            raise ValueError("A nonempty cache passphrase is required")
        self.path = Path(path).expanduser()
        self._passphrase = passphrase.encode("utf-8")

    def _fernet(self, salt):
        key = Scrypt(salt=salt, length=32, n=2**14, r=8, p=1).derive(self._passphrase)
        return Fernet(base64.urlsafe_b64encode(key))

    def load(self):
        if not self.path.exists():
            return None
        raw = self.path.read_bytes()
        if not raw.startswith(b"CHERY1\x00") or len(raw) < 24:
            raise AuthenticationError("Invalid encrypted session file")
        salt = raw[7:23]
        try:
            return json.loads(self._fernet(salt).decrypt(raw[23:]))
        except (InvalidToken, ValueError):
            raise AuthenticationError("Cache passphrase is wrong or session file was modified") from None

    def save(self, value):
        reject_passwords(value)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        salt = secrets.token_bytes(16)
        raw = b"CHERY1\x00" + salt + self._fernet(salt).encrypt(json.dumps(value).encode("utf-8"))
        fd, temp = tempfile.mkstemp(dir=self.path.parent, prefix=".chery-session-")
        try:
            os.chmod(temp, 0o600)
            with os.fdopen(fd, "wb") as file:
                file.write(raw)
                file.flush()
                os.fsync(file.fileno())
            os.replace(temp, self.path)
        finally:
            if os.path.exists(temp):
                os.unlink(temp)

    def clear(self):
        self.path.unlink(missing_ok=True)


def import_validation_session(directory, destination):
    """One-time migration from this investigation's Keychain namespace; no APK dependency."""
    import hashlib
    service = "local.chery.validation." + hashlib.sha256(str(Path(directory).expanduser().resolve()).encode()).hexdigest()[:16]
    cached = MacOSKeychainStore(service).load()
    if not cached or not cached.get("app", {}).get("accessToken"):
        raise AuthenticationError("No cached validation session found")
    destination.save(Session.from_cache(cached).to_cache())
