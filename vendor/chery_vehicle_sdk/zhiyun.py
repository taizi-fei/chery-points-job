"""Independent Zhiyun 0300 client. No automatic command retries or Chery token reuse."""
import base64
import copy
import hashlib
import math
import re
import threading
import time
import uuid
from contextlib import contextmanager
from dataclasses import dataclass, field
import requests
from .capabilities import integer_code
from .zhiyun_responses import normalize_zhiyun_state, normalize_zhiyun_receipt, normalize_zhiyun_error

ENDPOINT = 'https://cloudrivechery.mychery.com/cheryT15/app/command.do'

class ZhiyunError(Exception):
    def __init__(self, kind, code='', server_message=''):
        self.kind, self.code, self.server_message = kind, code, server_message
        super().__init__(f'Zhiyun {kind}' + (f' ({code})' if code else ''))
    def normalized(self): return normalize_zhiyun_error(self.kind, self.code, self.server_message)

@dataclass(repr=False)
class ZhiyunSession:
    device_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    global_id: str = ''
    def __repr__(self): return 'ZhiyunSession(<redacted>)'
    def to_dict(self): return {'protocol': 'zhiyun0300', 'version': 1, 'device_id': self.device_id, 'global_id': self.global_id}
    @classmethod
    def from_dict(cls, value):
        if value.get('protocol') != 'zhiyun0300' or value.get('version') != 1 or not isinstance(value.get('device_id'), str) or not value['device_id'] or not isinstance(value.get('global_id'), str):
            raise ZhiyunError('invalid_session')
        return cls(value['device_id'], value['global_id'])

@dataclass(frozen=True, repr=False)
class ZhiyunTicket:
    vin: str
    sequence: str
    instruction: str
    def __repr__(self): return 'ZhiyunTicket(<redacted>)'
    def to_dict(self): return dict(vin=self.vin, sequence=self.sequence, instruction=self.instruction)

@dataclass
class ZhiyunReceipt:
    status: str
    result: str
    message: str
    state: dict = field(repr=False)
    def normalized(self): return normalize_zhiyun_receipt(self.status, self.result, self.message, self.state)

def prepare_zhiyun_command(action, *, minutes=5, temperature=24, air_type=1, sunroof_type=None):
    simple = {'find_car': ('1101', {}), 'lock': ('1104', {'0002': 0}), 'unlock': ('1104', {'0002': 1}),
              'engine_off': ('1103', {'0002': 0}), 'trunk_unlock': ('1106', {'0002': 1}), 'window_open': ('1107', {'3011': 3}),
              'window_vent': ('1107', {'3011': 1}), 'window_close': ('1107', {'3011': 0}),
              'electric_tailgate_open': ('1108', {'3023': 1}), 'electric_tailgate_close': ('1108', {'3023': 0})}
    if action in simple: return simple[action]
    if action in ['engine_on', 'air_on', 'air_temp']:
        if type(minutes) is not int or minutes not in [5, 10, 15]: raise ZhiyunError('invalid_input')
        if action == 'engine_on': return '1103', {'0002': 1, '300D': minutes}
    if action in ['air_on', 'air_temp', 'air_off']:
        if type(air_type) is not int or air_type != 1: raise ZhiyunError('unsupported_air_type')
        if action == 'air_off': return '1105', {'0002': 0, '3010': 1, '3001': 0}
        if type(temperature) is not int or not 16 <= temperature <= 32: raise ZhiyunError('invalid_input')
        return '1105', {'0002': 1, '3010': 1, '3001': temperature * 10, '300D': minutes}
    if action in ['sunroof_open', 'sunroof_vent', 'sunroof_close']:
        data = {'3017': {'sunroof_open': 1, 'sunroof_vent': 2, 'sunroof_close': 0}[action], '3025': 11}
        if sunroof_type is not None:
            if type(sunroof_type) is not int or sunroof_type not in [0, 1]: raise ZhiyunError('invalid_input')
            data['3026'] = sunroof_type
        return '1109', data
    raise ZhiyunError('unsupported_command')

class ZhiyunClient:
    """Serial client. Caller must persist an in-flight marker BEFORE submit and secure returned tickets."""
    def __init__(self, session=None, http=None):
        self._session = copy.deepcopy(session or ZhiyunSession())
        self.http = http if http is not None else requests.Session()
        if http is None: self.http.trust_env = False
        self._lock = threading.Lock()
        self._blocked = False
        self.outstanding_ticket = None
    def __repr__(self): return 'ZhiyunClient(<redacted>)'
    def close(self): self.http.close()
    def export_session(self): return copy.deepcopy(self._session)
    @contextmanager
    def _operation(self):
        if not self._lock.acquire(blocking=False): raise ZhiyunError('busy')
        try: yield
        finally: self._lock.release()
    def _call(self, service, data, auth=False):
        if not auth and not self._session.global_id: raise ZhiyunError('authentication')
        payload = dict(requestId=uuid.uuid4().hex, version='0300', businessId='100',
                       globalId='' if auth else self._session.global_id, serviceType=service, data=data)
        try:
            r = self.http.post(ENDPOINT, json=payload, headers={'Accept': 'application/json', 'Content-Type': 'application/json', 'User-Agent': 'Android Device'}, timeout=65, allow_redirects=False)
        except requests.RequestException: raise ZhiyunError('transport') from None
        if r.status_code != 200: raise ZhiyunError('http', str(r.status_code))
        try: value = r.json()
        except (ValueError, TypeError): raise ZhiyunError('protocol') from None
        if not isinstance(value, dict) or not isinstance(value.get('resultCode'), str) or not value['resultCode']: raise ZhiyunError('protocol')
        if value['resultCode'] != '0200':
            if value['resultCode'] == '0406': self._session.global_id = ''
            raise ZhiyunError('service', value['resultCode'], str(value.get('resultMsg', '')))
        return value
    @staticmethod
    def _phone(phone):
        if not isinstance(phone, str) or not re.fullmatch(r'[0-9]{11}', phone): raise ZhiyunError('invalid_input')
    @staticmethod
    def _code(code):
        if not isinstance(code, str) or not re.fullmatch(r'[0-9]{4,8}', code): raise ZhiyunError('invalid_input')
    def send_login_code(self, phone):
        with self._operation():
            self._phone(phone); self._call('920', dict(appName='0', telephone=phone, type='7'), True)
    def send_device_code(self, phone):
        with self._operation():
            self._phone(phone); self._call('107', dict(appName='0', loginName=phone, loginMethod='2'), True)
    def verify_device(self, phone, code):
        with self._operation():
            self._phone(phone); self._code(code)
            self._call('108', dict(appName='0', deviceId=self._session.device_id, loginName=phone, loginMethod='2', validateCode=code), True)
    def login(self, phone, code):
        with self._operation():
            self._phone(phone); self._code(code)
            if not self._session.device_id: raise ZhiyunError('invalid_session')
            self._session.global_id = ''
            self._call('921', dict(telephone=phone, type='7', validateCode=code), True)
            v = self._call('105', dict(telephone=phone, validateCode=code, appName='0', appType='0', deviceId=self._session.device_id, token=self._session.device_id), True)
            if not isinstance(v.get('globalId'), str) or not v['globalId']: raise ZhiyunError('protocol')
            self._session.global_id = v['globalId']
    def vehicles(self):
        with self._operation(): return self._vehicles()
    def _vehicles(self):
        data = self._call('900', {}).get('data')
        if not isinstance(data, dict) or not isinstance(data.get('vehicleList'), list): raise ZhiyunError('protocol')
        return data['vehicleList']
    def permissions(self, vin):
        with self._operation():
            if not isinstance(vin, str) or not vin.strip(): raise ZhiyunError('invalid_input')
            cars = [c for c in self._vehicles() if isinstance(c, dict) and c.get('vin') == vin]
            if len(cars) != 1: raise ZhiyunError('invalid_input')
            data = {'vin': vin}
            flag = integer_code(cars[0].get('isBluetoothAuth'))
            if flag in ['0', '1']: data['isBluetoothAuth'] = flag
            value = self._call('972', data).get('data')
            if not isinstance(value, dict): raise ZhiyunError('protocol')
            return value
    def vehicle_state(self, vin):
        with self._operation():
            if not isinstance(vin, str) or not vin: raise ZhiyunError('invalid_input')
            return self._call('911', dict(vin=vin)).get('data')
    def normalized_vehicle_state(self, vin):
        raw = self.vehicle_state(vin)
        if not isinstance(raw, dict) or raw.get("vin") != vin: raise ZhiyunError("protocol")
        return normalize_zhiyun_state(raw)
    def restore_ticket(self, ticket):
        with self._operation():
            if self._blocked: raise ZhiyunError('unresolved')
            if not ticket.vin or not ticket.sequence: raise ZhiyunError('invalid_input')
            self.outstanding_ticket = ticket; self._blocked = True
    def acknowledge_vehicle_checked(self):
        with self._operation(): self._blocked = False; self.outstanding_ticket = None
    def submit(self, action, vin, *, credential='native_passwordless', pin=None, **parameters):
        with self._operation():
            if self._blocked: raise ZhiyunError('unresolved')
            instruction, paras = prepare_zhiyun_command(action, **parameters)
            data = dict(vin=vin, instruction=instruction, paras=paras)
            if credential == 'native_passwordless': data['passwordType'] = '2'
            elif credential == 'numeric_pin' and isinstance(pin, str) and re.fullmatch(r'[0-9]+', pin):
                data.update(passwordType='0', safePasswd=base64.b64encode(hashlib.sha256(pin.encode()).hexdigest().encode()).decode())
            else: raise ZhiyunError('invalid_input')
            if not vin or not any(isinstance(c, dict) and c.get('vin') == vin for c in self._vehicles()): raise ZhiyunError('invalid_input')
            self._blocked = True
            try: v = self._call('970', data)
            except ZhiyunError as e:
                if e.kind == 'service': self._blocked = False; raise
                raise ZhiyunError('uncertain') from None
            d = v.get('data')
            if not isinstance(d, dict) or str(d.get('result')) != '1' or not isinstance(d.get('seq'), str) or not d['seq']: raise ZhiyunError('uncertain')
            t = ZhiyunTicket(vin, d['seq'], instruction); self.outstanding_ticket = t
            return t
    def receipt(self, ticket):
        with self._operation():
            data = self._call('911', dict(vin=ticket.vin)).get('data')
            if not isinstance(data, dict): raise ZhiyunError('protocol')
            match = data.get('vin') == ticket.vin and data.get('seq') == ticket.sequence
            result = str(data.get('result', '')) if match else ''
            status = 'succeeded' if result == '0' else 'failed' if result == '1' else 'pending'
            if result == '5' or (result == '4' and ticket.instruction == '1109' and str(data.get('hasAsy')) == '0'): status = 'requires_vehicle_confirmation'
            if self.outstanding_ticket == ticket and status in ['succeeded', 'failed']: self._blocked = False; self.outstanding_ticket = None
            return ZhiyunReceipt(status, result, str(data.get('msg', '')) if match else '', data)
    def wait_for_receipt(self, ticket, *, deadline=65, interval=5):
        if not math.isfinite(deadline) or not math.isfinite(interval) or deadline <= 0 or interval < 1: raise ZhiyunError('invalid_input')
        end = time.monotonic() + deadline
        while True:
            value = self.receipt(ticket)
            if value.status != 'pending': return value
            remaining = end - time.monotonic()
            if remaining <= 0: raise ZhiyunError('deadline')
            time.sleep(min(interval, remaining))
