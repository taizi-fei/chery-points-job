from dataclasses import dataclass, field, asdict
from .energy import vehicle_energy
from datetime import datetime
import time
import uuid

@dataclass(repr=False)
class Session:
    phone: str = ""
    device_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    app: dict = field(default_factory=dict)
    sdk: dict = field(default_factory=dict)

    def to_cache(self):
        return {"version": 1, "phone": self.phone, "device_id": self.device_id,
                "app": {k: self.app[k] for k in ("accessToken", "refreshToken", "expireAt", "refreshExpireAt") if k in self.app},
                "sdk": {k: self.sdk[k] for k in ("sdk_token", "sdk_token_expire", "sdk_refresh_token", "sdk_refresh_token_expire", "userId", "dtspUserId", "stspUserId", "appSecret") if k in self.sdk}}

    @classmethod
    def from_cache(cls, value):
        if value.get("version") != 1:
            raise ValueError("Unsupported session format")
        return cls(phone=value.get("phone", ""), device_id=value.get("device_id") or str(uuid.uuid4()),
                   app=dict(value.get("app") or {}), sdk=dict(value.get("sdk") or {}))

@dataclass(repr=False, frozen=True)
class CommandTicket:
    vin: str
    seq: str
    action: str
    accepted: bool = True
    platform: int = 0

    def to_dict(self):
        return {"vin_suffix": self.vin[-4:], "action": self.action, "accepted": self.accepted}

@dataclass(frozen=True)
class CommandResult:
    status: str
    result_code: str = ""
    result_time: str = ""
    reasons: tuple = ()
    message: str = ""

    @property
    def succeeded(self):
        return self.status == "success"

@dataclass(repr=False)
class VehicleState:
    values: dict
    fetched_at: float = field(default_factory=time.time)

    @property
    def data_time(self):
        return self.values.get("time")

    def to_dict(self, include_location=False):
        exclude = {"vin"} if include_location else {"vin", "lat", "lon"}
        return {k: v for k, v in self.values.items() if k not in exclude}

    @property
    def energy(self):
        return vehicle_energy(self.values)

    def summary(self):
        v = self.values
        return {"data_time": self.data_time,
                "door_lock": {"0": "locked", "1": "unlocked"}.get(str(v.get("doorLock")), "unknown"),
                "engine": {"0": "off", "1": "on"}.get(str(v.get("engineState")), "unknown"),
                "air": {"0": "on", "1": "off"}.get(str(v.get("airState")), "unknown"),
                "odometer": v.get("odometer"), "fuel_percent": v.get("oilSurplus"),
                "remaining_range": v.get("mileageSurplus"), **self.energy}

def is_expired(value, margin=30, now=None):
    if value is None:
        return False
    try:
        stamp = float(value)
        if stamp > 1e11:
            stamp /= 1000
    except (TypeError, ValueError):
        try:
            stamp = datetime.fromisoformat(str(value).replace("Z", "+00:00")).timestamp()
        except (TypeError, ValueError):
            return False
    return stamp <= (time.time() if now is None else now) + margin
