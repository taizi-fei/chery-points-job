"""STSP transport, limited verified controls and receipt decoding."""
import base64
import hashlib
import json
import re
import secrets
import time
import math
from datetime import datetime
from importlib.resources import files
from cryptography.hazmat.primitives.serialization import load_der_public_key
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.padding import PKCS7
from .errors import AuthenticationError, BusinessError, ProtocolError, UnsupportedFeature

AUTH = '/app-vehicle/v1/appKey/sdkAuth'
STATE = '/app-vehicle/v2/appVehicle/queryVehStatusEV'
PERMISSIONS = '/app-vehicle/v1/appVehicle/getVehFuns'
CONTROL = '/app-vehicle/v1/appVehicle/remoteControl'
RESULT = '/app-vehicle/v1/appVehicle/remote/result'

def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'))

def derived_key(value):
    return hashlib.md5(value.encode()).hexdigest()[8:24].encode()

def aes(value, key, encrypt):
    cipher = Cipher(algorithms.AES(key), modes.ECB())
    if encrypt:
        pad = PKCS7(128).padder()
        raw = pad.update(value) + pad.finalize()
        enc = cipher.encryptor()
        return enc.update(raw) + enc.finalize()
    dec = cipher.decryptor()
    raw = dec.update(value) + dec.finalize()
    pad = PKCS7(128).unpadder()
    return pad.update(raw) + pad.finalize()

def rsa_response(raw, key):
    """Recover the server's public-key-readable PKCS1 block encoding."""
    numbers = key.public_numbers()
    size = (key.key_size + 7) // 8
    if not raw or len(raw) % size or len(raw) > 1024 * 1024:
        raise ProtocolError('Invalid STSP RSA response size')
    out = bytearray()
    for i in range(0, len(raw), size):
        number = int.from_bytes(raw[i:i+size], 'big')
        if number >= numbers.n:
            raise ProtocolError('Invalid STSP RSA block')
        block = pow(number, numbers.e, numbers.n).to_bytes(size, 'big')
        end = block.find(b'\0', 2)
        if block[:2] != b'\0\1' or end < 10 or block[2:end] != b'\xff' * (end - 2):
            raise ProtocolError('Invalid STSP RSA padding')
        out.extend(block[end+1:])
    return bytes(out)

def envelope(config, path, body, encrypted):
    stamp = str(int(time.time() * 1000))
    data = {'apiCode': path, 'appId': config['app_id'], 'body': compact(body),
            'randomstr': secrets.token_hex(16),
            'transationid': config['app_id'] + datetime.now().strftime('%Y%m%d%H%M%S') + ''.join(str(secrets.randbelow(10)) for _ in range(8)),
            'timestamp': stamp}
    canonical = ''.join(k + '=' + data[k].strip() + '&' for k in sorted(data)) + 'secretKey=' + config['app_secret']
    data['sign'] = base64.b64encode(hashlib.sha256(canonical.encode()).digest()).decode().upper()
    data['body'] = base64.b64encode(encrypted).decode()
    return data

def read(client, path, vin, extra=None, before_send=None, timeout=None):
    if path not in (STATE, PERMISSIONS, CONTROL, RESULT):
        raise UnsupportedFeature('Unsupported STSP route')
    client._ensure_sdk()
    token = client.session.sdk.get('sdk_token')
    user = client.session.sdk.get('stspUserId')
    if not isinstance(token, str) or not token.strip() or any(ord(c) < 32 or ord(c) == 127 for c in token) or not isinstance(user, str) or not user:
        raise AuthenticationError('STSP requires a usable SDK token and stspUserId')
    config = json.loads(files('chery_vehicle_sdk').joinpath('stsp_defaults.json').read_text())
    if not config['base_url'].startswith('https://'):
        raise ProtocolError('STSP requires HTTPS')
    key = load_der_public_key(base64.b64decode(config['public_key_base64'], validate=True))

    def request(route, body, aes_key=None):
        raw = compact(body).encode()
        encrypted = key.encrypt(raw, padding.PKCS1v15()) if aes_key is None else aes(raw, aes_key, True)
        if route == CONTROL and before_send:
            before_send()
        value = client._http('POST', config['base_url'].rstrip('/') + route,
                             json=envelope(config, route, body, encrypted), headers={
                                 'Access_token': token, 'channelCode': config['brand'],
                                 'channel_code': config['brand'], 'X-BIZ-BRAND': config['brand']}, **({'timeout': timeout} if timeout is not None else {}))
        if value.get('status') != 'SUCCEED' or str(value.get('errorCode')) != '200':
            message = '；'.join(str(value[k]) for k in ('errorMessage', 'extMessage') if value.get(k))
            raise BusinessError(value.get('errorCode', 'missing'), route, server_message=message)
        if value.get('apiCode') and value['apiCode'] != route:
            raise ProtocolError('STSP response route mismatch')
        try:
            encoded = base64.b64decode(re.sub(r'[ \t\r\n]', '', value['body']), validate=True)
            plain = rsa_response(encoded, key) if aes_key is None else aes(encoded, aes_key, False)
            result = json.loads(plain)
        except (KeyError, TypeError, ValueError) as error:
            raise ProtocolError('Invalid STSP response body') from error
        if not isinstance(result, dict):
            raise ProtocolError('STSP response body must be an object')
        return result

    binding = (token, user, client.session.device_id)
    cached = client._stsp_session
    if cached is None or cached[0] != binding:
        client._stsp_session = None
        auth = request(AUTH, {'userId': user, 'phoneSn': client.session.device_id,
                              'osType': 'ANDROID', 'osVersion': '33', 'deviceToken': ''})
        if not isinstance(auth.get('aesKey'), str) or not auth['aesKey'] or not isinstance(auth.get('userId'), str) or not auth['userId']:
            raise ProtocolError('STSP auth requires aesKey and userId')
        client._stsp_session = (binding, auth)
    auth = client._stsp_session[1]
    return request(path, {**(extra or {}), 'userId': auth['userId'], 'vin': vin}, derived_key(auth['aesKey']))

def command(action, params):
    if action == 'air' and 'frontDefrosting' in params:
        if set(params) != {'frontDefrosting'}: raise UnsupportedFeature('STSP defrost must be an independent request')
        value = params['frontDefrosting']
        if type(value) is not str or value not in ('0','1'): raise ValueError('Defrost requires string 0/1')
        return {'code':'DEFROSTING','value':2 if value == '0' else 1}
    common = {'find_car': ('FindCar', 'controlType', {'1': 0, '2': 1, '3': 2}), 'sunroof': ('SkyWindow', 'controlType', {'0': 1, '1': 0, '2': 3}), 'charge_start_stop_control': ('CHARGE_TYPE', 'controlType', {'0': 0, '1': 2}), 'steering_wheel_control': ('STEERING_WHEEL_HEATING', 'controlType', {'0': 2, '1': 1})}
    if action in common:
        code, field, values = common[action]
        allowed = {field} | ({'skylightType'} if action == 'sunroof' else {'level'} if action == 'steering_wheel_control' else set())
        if set(params) - allowed or (action == 'sunroof' and params.get('skylightType') != '0'):
            raise UnsupportedFeature('STSP cannot express these parameters')
        value = params.get(field)
        if action == 'find_car':
            if type(value) is not int: raise ValueError('find_car requires integer mode')
            value = str(value)
        if type(value) is not str or value not in values: raise ValueError('Unsupported STSP control mode')
        command = {'code':code, 'value':values[value]}
        if action == 'steering_wheel_control':
            level = params.get('level', 0)
            if type(level) is not int or not 0 <= level <= 2147483647: raise ValueError('Invalid heating level')
            command['extCmd'] = [{'code':'STEERING_WHEEL_HEATING_TEMPT','value':0},{'code':'HEATING_GEAR_TEMPT','value':level}]
        return command
    if action in ('lock', 'unlock'):
        return {'code': 'Fortification', 'value': '1' if action == 'unlock' else '0'}
    family = 'engine' if action in ('engine_start', 'engine_stop') else 'tailgate' if action.startswith('tailgate_') else 'window' if action.startswith('window_') else action
    if family in ('engine', 'tailgate', 'voltage'):
        if set(params) - {'controlType', 'times'}:
            raise UnsupportedFeature('Unsupported STSP switch parameters')
        state = str(params.get('controlType', ''))
        if state not in ('0', '1'):
            raise ValueError('STSP switch requires controlType 0 or 1')
        return {'code': {'engine':'StartVehicle','tailgate':'TRUNK_DOOR','voltage':'POWER_PHEV'}[family], 'value': 1 if state == '1' else 2}
    if family == 'window':
        if set(params) != {'controlType'}:
            raise UnsupportedFeature('Use raw STSP for individual window control')
        state = str(params['controlType'])
        if state in ('0', '2'):
            return {'code':'WINDOW_ALL', 'value':2 if state == '0' else 1}
        if state == '1':
            return {'code':'WinSkylight', 'extCmd':[{'code':x,'value':2} for x in ('leftBackWindow','rightBackWindow','leftFrontWindow','rightFrontWindow')]}
        raise ValueError('Unsupported STSP window mode')
    if action == 'back_lock_control':
        if params:
            raise UnsupportedFeature('STSP back lock open takes no parameters')
        return {'code':'TRUNK_DOOR','value':1}
    if action in ('vehicle_start_control', 'vehicle_temp_start'):
        if params:
            raise UnsupportedFeature('STSP remote vehicle start takes no parameters')
        return {'code':'REMOTE_START_UP','value':0}
    if action == 'seat':
        heat = {'mSeatHeating':'LEFTHEAT', 'pSeatHeating':'RIGHTHEAT',
                'blSeatHeating':'BACKLEFTHEAT', 'bmSeatHeating':'BACKMIDDLEHEAT',
                'brSeatHeating':'BACKRIGHTHEAT'}
        vent = {'mSeatAiry':'LEFTBLOW', 'pSeatAiry':'RIGHTBLOW'}
        if set(params) - (set(heat) | set(vent)):
            raise UnsupportedFeature('STSP seat does not map duration, rear ventilation or third row')
        if not params:
            raise ValueError('seat requires at least one seat field')
        if set(params) & set(heat) and set(params) & set(vent):
            raise UnsupportedFeature('STSP cannot combine seat heating and ventilation')
        if any(type(value) is not str or value not in ('0', '1', '2', '3') for value in params.values()):
            raise ValueError('Seat level must use protocol string enum 0..3')
        mapping = heat if set(params) & set(heat) else vent
        value = {'code':'SEAT_HEATING' if mapping is heat else 'SEAT_VEN', 'value':1}
        # Original SDK emits whole-group off only when all five heat positions are explicit zero.
        if mapping is heat and all(params.get(key) == '0' for key in heat):
            value['value'] = 2
        else:
            value['extCmd'] = [{'code':code, 'value':8 if params[key] == '0' else int(params[key])}
                               for key, code in mapping.items() if key in params]
        return value
    if action in ('air', 'air_start', 'air_stop'):

        if set(params) - {'airType', 'airControlType', 'temperature', 'times'} or str(params.get('airType', '0')) != '0':
            raise UnsupportedFeature('STSP does not map other cabin controls')
        state = params.get('airControlType')
        if state not in ('0', '1'):
            raise UnsupportedFeature('STSP supports only AC on/off')
        value = {'code': 'AutoAirConditioner', 'value': int(state)}
        if state == '1':
            if 'temperature' not in params:
                raise ValueError('STSP AC start requires temperature')
            temperature = float(params['temperature'])
            if not 16 <= temperature <= 32:
                raise ValueError('STSP AC temperature must be between 16 and 32')
            value['extCmd'] = [{'code': field, 'value': temperature} for field in ('mainAcTemperature', 'viceAcTemperature')]
        return value
    raise UnsupportedFeature('No STSP facade mapping; use submit_stsp_experimental with an explicit command')

def validate_command(value):
    """Bound raw command trees without replacing protocol enum semantics."""
    nodes = 0
    def visit(node, depth):
        nonlocal nodes
        nodes += 1
        if nodes > 128 or depth > 8 or not isinstance(node, dict):
            raise ValueError('Invalid or oversized STSP command tree')
        code = node.get('code')
        if not isinstance(code, str) or not code or len(code) > 128 or any(ord(x) < 32 or ord(x) == 127 for x in code):
            raise ValueError('STSP command requires a nonempty code')
        for key, item in node.items():
            if not isinstance(key, str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{0,127}', key):
                raise ValueError('Invalid STSP command field')
            if key in {'userId', 'vin', 'path', 'apiCode', 'appId', 'body', 'command', 'modelCode', 'pcode'}:
                raise ValueError('STSP identity and routing fields cannot be supplied inside a command')
            if key == 'extCmd':
                if not isinstance(item, list) or len(item) > 32:
                    raise ValueError('STSP extCmd requires a bounded array')
                for child in item:
                    visit(child, depth + 1)
            elif not (item is None or isinstance(item, (str, bool, int, float))) or isinstance(item, float) and not math.isfinite(item):
                raise ValueError('STSP command fields must be JSON scalars')
    visit(value, 0)
    encoded = compact(value)
    if len(encoded.encode()) > 65536:
        raise ValueError('STSP command is too large')
    return json.loads(encoded)

def receipt(value, ticket):
    from .models import CommandResult
    if str(value.get('sendId', '')) != ticket.seq or value.get('vin', ticket.vin) != ticket.vin:
        raise ProtocolError('STSP receipt does not match command ticket')
    code = str(value.get('status') or '')
    state = 'success' if code in ('CMD_SUCCEED', 'CMD_START_SUCCEED') else 'pending' if code == 'CMD_PROCESSING' else 'failed'
    reason = str(value.get('failedReason') or '').removeprefix('Tbox上报：')
    return CommandResult(state, code, str(value.get('responseTime') or ''), (reason,) if reason else (), reason)

def normalize_state(value):
    out = dict(value)
    for source, target in (('soc', 'electricitySurplus'), ('electricEnduranceMileage', 'electricitymileage'), ('latitude', 'lat'), ('longitude', 'lon')):
        if source in out:
            out[target] = out[source]
    out.pop('latitude', None)
    out.pop('longitude', None)
    if 'doorLock' in out:
        out['stspRawDoorLock'] = value['doorLock']
        out['doorLock'] = {'1': '0', '2': '1'}.get(str(value['doorLock']), '0xFFFF')
    if 'trunkDoor' in out:
        out['stspRawTrunkDoor'] = value['trunkDoor']
        out['trunkDoor'] = {'2': '0', '1': '1'}.get(str(value['trunkDoor']), '0xFFFF')
    return out
