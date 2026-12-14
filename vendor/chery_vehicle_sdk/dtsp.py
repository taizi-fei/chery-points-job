"""DTSP platform=1 wire contract; distinct from NTSP signing and receipts."""
import base64
import hashlib
import json
import re
import secrets
import string
from .errors import UnsupportedFeature
from .models import CommandResult

BASE = "https://cloudrivechery.mychery.com:443"
APP_ID = "356309228802482809"
APP_SECRET = "Zm4LAgCQ1ArUG0lJD1RGxDSj1Q4x3ZiRYUaxgCypOCtt4dV48ruIgXJfZQSi3AKk"
STATE_PATH = "/cheryAppData/vehicleRealtimeData/getVehicleConditionData"
PERMISSIONS_PATH = "/cheryAppData/baseData/vehicle/permissionList"
RESULT_PATH = "/cheryAppControl/remoteResult/find"


def random_id():
    return "".join(secrets.choice(string.ascii_letters + string.digits) for _ in range(32))


def envelope(body, app_id=APP_ID, secret=APP_SECRET, request_id=None):
    value = {"appId": app_id, "data": json.dumps(body, separators=(",", ":"), ensure_ascii=False),
             "requestId": request_id or random_id(), "version": "0100"}
    canonical = "".join(k + "=" + value[k] + "&" for k in sorted(value)) + "secretKey=" + secret
    value["sign"] = base64.b64encode(hashlib.sha256(canonical.encode("utf-8")).digest()).decode().upper()
    return value


def _number(value):
    if isinstance(value, bool) or not re.fullmatch(r"-?\d+", str(value), flags=re.ASCII):
        raise ValueError("DTSP requires an integer value")
    return int(value)


def translate(action, params):
    """Translate supported NTSP facade parameters; never drop unsupported intent."""
    families = {"unlock": "lock", "engine_start": "engine", "engine_stop": "engine"}
    family = families.get(action, action)
    if action.startswith("window_"):
        family = "window"
    elif action.startswith("tailgate_"):
        family = "tailgate"
    simple = {"lock": ("doorState", {"lockType": "doorState"}),
              "engine": ("engineState", {"controlType": "engineState", "times": "engineTime"}),
              "tailgate": ("liftgateOperateState", {"controlType": "liftgateOperateState"})}
    if family in simple:
        suffix, mapping = simple[family]
        if set(params) - set(mapping):
            raise UnsupportedFeature("Parameters are not supported by the DTSP adapter")
        body = {mapping[k]: v for k, v in params.items()}
    elif family == "window":
        if set(params) != {"controlType"} or str(params["controlType"]) not in ("0", "1", "2", "3"):
            raise UnsupportedFeature("DTSP supports whole-window modes only")
        suffix, body = "windowState", {"windowState": {"0": "0", "1": "3", "2": "1", "3": "2"}[str(params["controlType"]) ]}
    elif family == "find_car":
        if params != {"controlType": 3}:
            raise UnsupportedFeature("DTSP find-car supports the combined horn/light mode only")
        suffix, body = "findCar", {}
    elif family == "seat":
        mapping = {"mSeatHeating": "dSeatHeatingState", "pSeatHeating": "pSeatHeatingState",
                   "mSeatAiry": "dSeatVentilateState", "pSeatAiry": "pSeatVentilateState",
                   "blSeatHeating": "lSeatHeatingState2", "bmSeatHeating": "mSeatHeatingState2",
                   "brSeatHeating": "rSeatHeatingState2", "blSeatAiry": "lSeatVentilateState2",
                   "bmSeatAiry": "mSeatVentilateState2", "brSeatAiry": "rSeatVentilateState2",
                   "times": "airTime"}
        if set(params) - set(mapping):
            raise UnsupportedFeature("Seat parameters are not supported by the DTSP adapter")
        if not any(key != "times" for key in params):
            raise ValueError("seat requires at least one seat field")
        suffix, body = "airState", {}
        for key, value in params.items():
            number = _number(value)
            if (key == "times" and number <= 0) or (key != "times" and not 0 <= number <= 3):
                raise ValueError("Invalid seat level or duration")
            body[mapping[key]] = str(number)
    elif family == "air":
        mapping = {"airType": "airType", "airControlType": "airState", "temperature": "airTemperature",
                   "times": "airTime", "airPurControlType": "airPurification", "frontDefrosting": "fWinHeatingState",
                   "backDefrosting": "rWinHeatingState", "mSeatHeating": "dSeatHeatingState",
                   "pSeatHeating": "pSeatHeatingState", "mSeatAiry": "dSeatVentilateState",
                   "pSeatAiry": "pSeatVentilateState", "blSeatHeating": "lSeatHeatingState2",
                   "brSeatHeating": "rSeatHeatingState2", "bmSeatHeating": "mSeatHeatingState2",
                   "blSeatAiry": "lSeatVentilateState2", "brSeatAiry": "rSeatVentilateState2",
                   "bmSeatAiry": "mSeatVentilateState2"}
        if set(params) - set(mapping):
            raise UnsupportedFeature("Air parameters are not supported by the DTSP adapter")
        suffix, body = "airState", {}
        for key, value in params.items():
            body[mapping[key]] = value if key == "temperature" else (
                _number(value) if key in ("airType", "airControlType") else str(_number(value)))
    else:
        raise UnsupportedFeature("This action is not supported by the DTSP adapter")
    return "/cheryAppControl/vehicleRemoteControl/vehicleCommand/" + suffix, body


def receipt(body, ticket):
    if not isinstance(body, dict) or body.get("seq") != ticket.seq or body.get("vin") != ticket.vin:
        return CommandResult("pending")
    result = str(body.get("result", ""))
    if not re.fullmatch(r"-?\d+", result, flags=re.ASCII):
        return CommandResult("pending")
    message = body.get("codeMsg") if isinstance(body.get("codeMsg"), str) else ""
    if int(result) != 0:
        return CommandResult("failed", result, str(body.get("time", "")), tuple(body.get("codeList") or ()), message)
    if str(body.get("asyncLater", "")) == "1" or str(body.get("num", "")) == "0":
        return CommandResult("intermediate", result, message=message)
    return CommandResult("success", result, str(body.get("time", "")), message=message)
