"""Schema for original NTSP control serializers, independent of model capability."""
import copy
import json
from functools import lru_cache
from importlib.resources import files

@lru_cache(maxsize=1)
def _catalog():
    return json.loads(files('chery_vehicle_sdk').joinpath('control_catalog.json').read_text())['controls']

def control_catalog():
    """Return a defensive copy. Presence does not establish vehicle support."""
    return copy.deepcopy(_catalog())

def prepare_control(action, params):
    spec = _catalog().get(action)
    if spec is None or not isinstance(params, dict):
        raise ValueError('Unknown control or invalid parameters')
    out = copy.deepcopy(params)
    if set(out) - set(spec['fields']):
        raise ValueError('Unknown or reserved control field')
    for key, value in spec['constants'].items():
        if key in out and out[key] != value:
            raise ValueError('Fixed protocol field cannot be overridden')
        out[key] = value
    for trigger, allowed in spec.get('branches', {}).items():
        if out.get(trigger) is not None and any(k not in allowed and v is not None for k,v in out.items()):
            raise ValueError('Incompatible control parameter branches')
    out = _object(out, spec['fields'])
    if action == 'seat' and not any(key != 'times' for key in out):
        raise ValueError('seat requires at least one seat field')
    return out

def _object(value, fields):
    if not isinstance(value, dict) or set(value) - set(fields):
        raise ValueError('Unknown control object field')
    out = copy.deepcopy(value)
    for key, field in fields.items():
        item = out.get(key)
        if item is None:
            if 'default' in field: item = copy.deepcopy(field['default'])
            elif field.get('required'):
                raise ValueError('Missing required control field: ' + key)
            else:
                out.pop(key, None)
                continue
        out[key] = _value(item, field)
    return out

def _value(value, field):
    kind = field['type']
    if kind == 'object': return _object(value, field.get('fields', {}))
    if kind == 'array':
        if not isinstance(value, list): raise ValueError('Expected control array')
        return [_value(v, field['items']) for v in value] if 'items' in field else copy.deepcopy(value)
    if not ((kind == 'string' and isinstance(value, str)) or (kind == 'integer' and type(value) is int)):
        raise ValueError('Invalid control field type')
    if field.get('enum') and str(value) not in field['enum']:
        raise ValueError('Invalid control field enum')
    return value
