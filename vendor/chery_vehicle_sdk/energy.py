"""Traction battery fields; never infer state of charge from charge time or 12V voltage."""
import math
import re

_DECIMAL = re.compile(r'[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)\Z', re.ASCII)

def _number(value, maximum=None):
    if isinstance(value, bool): return None
    if isinstance(value, str):
        value = value.strip()
        if not _DECIMAL.fullmatch(value): return None
    elif not isinstance(value, (int, float)): return None
    try: number = float(value)
    except (TypeError, ValueError, OverflowError): return None
    if not math.isfinite(number) or number < 0 or (maximum is not None and number > maximum): return None
    return number

def vehicle_energy(values):
    return {'battery_percent': _number(values.get('electricitySurplus'), 100),
            'electric_range': _number(values.get('electricitymileage'))}
