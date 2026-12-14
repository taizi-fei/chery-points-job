"""Additive, vendor-specific response adapters. Raw responses remain unchanged."""
from .energy import _number, vehicle_energy

def _flag(v):
    if isinstance(v, str): return v.strip()
    if not isinstance(v, bool) and isinstance(v, (int, float)) and v in (0, 1): return str(int(v))
    return ''

def normalize_zhiyun_state(raw):
    if not isinstance(raw, dict): raise ValueError('Expected raw vehicle-state object')
    data_time = raw.get('time')
    online = {'0': False, '1': True}.get(_flag(raw.get('online')))
    return {'schema_version': 1, 'protocol': 'zhiyun0300',
            'data_time': data_time if isinstance(data_time, str) and data_time.strip() else None,
            'online': online,
            'door_lock': {'0': 'locked', '1': 'unlocked'}.get(_flag(raw.get('doorLock')), 'unknown'),
            'engine': {'0': 'off', '1': 'on'}.get(_flag(raw.get('engineState')), 'unknown'),
            'air': {'0': 'off', '1': 'on'}.get(_flag(raw.get('airState')), 'unknown'),
            'odometer': _number(raw.get('odometer')),
            'fuel_percent': _number(raw.get('oilSurplus'), 100),
            'remaining_range': _number(raw.get('mileageSurplus')), **vehicle_energy(raw)}

def normalize_zhiyun_receipt(status, result, message, state):
    status = {'succeeded': 'success', 'failed': 'failed', 'pending': 'pending',
              'requires_vehicle_confirmation': 'requires_vehicle_confirmation'}.get(status, 'pending')
    normalized = normalize_zhiyun_state(state)
    return {'schema_version': 1, 'protocol': 'zhiyun0300', 'status': status,
            'result_code': result, 'message': message, 'data_time': normalized['data_time'],
            'succeeded': status == 'success',
            'requires_vehicle_confirmation': status == 'requires_vehicle_confirmation',
            'vehicle_state': normalized}

def normalize_zhiyun_error(kind, code='', message=''):
    return {'schema_version': 1, 'protocol': 'zhiyun0300', 'status': 'error',
            'error_kind': kind, 'code': code, 'message': message, 'automatic_retry': False}
