"""Evidence-based vehicle metadata and nullable permissions, independent of control execution."""
import math
import re

def integer_code(value):
    if isinstance(value, bool): return None
    if isinstance(value, str):
        value = value.strip()
        return value if re.fullmatch(r'[0-9]+', value) else None
    if isinstance(value, int) and 0 <= value <= 9007199254740991: return str(value)
    if isinstance(value, float) and math.isfinite(value) and 0 <= value <= 9007199254740991 and value.is_integer(): return '0' if value == 0 else format(value, '.0f')
    return None

def zhiyun_permission(body, path):
    if not isinstance(path, (list, tuple)) or not 1 <= len(path) <= 8 or any(not isinstance(p, str) or not p.strip() for p in path):
        raise ValueError('Choose a nonempty permission path of at most eight IDs')
    root = body.get('authoriy') if isinstance(body, dict) else None
    children = root.get('children') if isinstance(root, dict) else None
    for segment in path:
        if not isinstance(children, list): return None
        matches = [n for n in children if isinstance(n, dict) and integer_code(n.get('id')) == segment.strip()]
        if len(matches) != 1: return None
        node = matches[0]
        state = integer_code(node.get('state'))
        if state == '0': return False
        if state != '1': return None
        children = node.get('children')
    return True

def chery_permission_listed(body, permission_id):
    if not isinstance(permission_id, str) or integer_code(permission_id) is None: raise ValueError('Choose a permission ID')
    if not isinstance(body, list) or not body: return None
    codes = [integer_code(n.get('id')) if isinstance(n, dict) else None for n in body]
    count = codes.count(permission_id.strip())
    if count == 1: return True
    if count > 1 or any(c is None for c in codes): return None
    return False

def vehicle_profile(vehicle, protocol, permissions=None):
    if not isinstance(vehicle, dict) or protocol not in ['chery', 'zhiyun0300']: raise ValueError('Choose a supported protocol and vehicle object')
    field = 'powerType' if protocol == 'chery' else 'engineType'
    code = integer_code(vehicle.get(field))
    kinds = {'2': 'hybrid', '3': 'fuel'}
    if protocol == 'zhiyun0300': kinds['1'] = 'electric'
    trunk = opened = closed = listed = trip = trip_management = trip_settings = None
    if protocol == 'zhiyun0300':
        trunk = zhiyun_permission(permissions, ['2','205','20502'])
        listed = zhiyun_permission(permissions, ['2','207'])
        opened = zhiyun_permission(permissions, ['2','207','20701'])
        closed = zhiyun_permission(permissions, ['2','207','20702'])
    elif integer_code(vehicle.get('platform')) == '2':
        listed = stsp_controls(permissions)['controls']['tailgate']['service_listed']
    else:
        a, b = chery_permission_listed(permissions, '207'), chery_permission_listed(permissions, '00717')
        listed = True if a is True or b is True else False if a is False and b is False else None
        legacy = integer_code(vehicle.get('platform')) == '0' or a is True
        def action(permission_id):
            value = chery_permission_listed(permissions, permission_id)
            if value is True: return True
            if value is False and legacy: return False
            return None
        trunk, opened, closed = action('20502'), action('20701'), action('20702')
        trip, trip_management, trip_settings = action('105'), action('40301'), action('40704')
    return {'schema_version':1,'protocol':protocol,'powertrain':kinds.get(code,'unknown'),
            'powertrain_field':field,'powertrain_code':code,
            'supports_remote_control':vehicle.get('supportControl') if type(vehicle.get('supportControl')) is bool else None,
            'trunk_unlock_authorized':trunk,'electric_tailgate_control_listed':listed,
            'electric_tailgate_open_authorized':opened,'electric_tailgate_close_authorized':closed,
            'electric_tailgate_hardware':None,
            'trip_view_authorized':trip,'trip_management_authorized':trip_management,
            'trip_settings_authorized':trip_settings}


def stsp_controls(permissions=None):
    """Parse STSP getVehFuns; listed != authorized != hardware != execution."""
    mapping = {'rapid_cool':None,'rapid_heat':None,'air_clean':None,'high_temperature_sterilize':None,'green_cabin':None,'pet_mode':None,'sentinel_mode':None,'defense_mode':None,'camping_mode':None,'vehicle_power':None,'phev_power':None,'air_purifier':None,'charging_flap':None,'charging_port_lock':'00764','nap_mode':None,'battery_preheat':None,'charge_limit':'00784','charge_schedule':'00720','travel_schedule':'00810','welcome_light':None,'low_beam':None,'vehicle_inspection':None,'cab_overheat':None,'remote_start':'00779','power_doors':None,'scene_control':None,'front_defrosting': '00657', 'lock': '00623', 'engine': '00779', 'air': '1010', 'window': '00715', 'tailgate': '00717', 'find_car': '00625', 'sunroof': '00714', 'charge_start_stop_control': '00749', 'steering_wheel_control': '00718', 'seat': '00719'}
    rows = permissions.get('funs') if isinstance(permissions, dict) else None
    valid = isinstance(rows, list) and bool(rows)
    ids = []
    if valid:
        for row in rows:
            code = row.get('cmdCode') if isinstance(row, dict) else None
            if type(code) is not str or not re.fullmatch(r'[A-Za-z0-9]+', code) or code in ids:
                valid = False; break
            ids.append(code)
    controls = {}
    for action, code in mapping.items():
        listed = (code in ids) if valid and code is not None else None
        controls[action] = {'sdk_supported':True, 'service_listed':listed,
            'account_authorized':None, 'hardware':None, 'executable':None, 'permission_code':code}
    return {'schema_version':1, 'platform':'2', 'controls':controls}
