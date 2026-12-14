"""Generated pure tyre alarm / low-voltage battery adapters. No vehicle requests."""
import math,re
SPEC={'protocols': ['ntsp', 'dtsp', 'stsp', 'zhiyun0300', 'qq'], 'battery_mapping_keys': ['voltage_field', 'voltage_unit', 'soc_field', 'warning_field', 'warning_active', 'warning_normal'], 'wheels': [{'position': 'front_left', 'pressure': 'lFrontTyre', 'kpa': 'leftFrontTyrekPa', 'temperature': 'lFrontTyreTemp', 'alarm': 'lFrontTyreCall', 'low_alarm': 'lFrontTyreLowCall', 'stsp_pressure': 'lfbfPsi', 'stsp_temperature': 'leftFrontTireTemperature'}, {'position': 'front_right', 'pressure': 'rFrontTyre', 'kpa': 'rightFrontTyrekPa', 'temperature': 'rFrontTyreTemp', 'alarm': 'rFrontTyreCall', 'low_alarm': 'rFrontTyreLowCall', 'stsp_pressure': 'rhbfPsi', 'stsp_temperature': 'rightFrontTireTemperature'}, {'position': 'rear_left', 'pressure': 'lRearTyre', 'kpa': 'leftRearTyrekPa', 'temperature': 'lRearTyreTemp', 'alarm': 'lRearTyreCall', 'low_alarm': 'lBackTyreLowCall', 'stsp_pressure': 'lfatPsi', 'stsp_temperature': 'leftBackTireTemperature'}, {'position': 'rear_right', 'pressure': 'rRearTyre', 'kpa': 'rightRearTyrekPa', 'temperature': 'rRearTyreTemp', 'alarm': 'rRearTyreCall', 'low_alarm': 'rBackTyreLowCall', 'stsp_pressure': 'rhatPsi', 'stsp_temperature': 'rightBackTireTemperature'}], 'alarms': {'0': {'name': 'normal', 'conditions': []}, '1': {'name': 'rapid_loss', 'conditions': ['rapid_loss']}, '2': {'name': 'low_pressure', 'conditions': ['low_pressure']}, '3': {'name': 'high_pressure', 'conditions': ['high_pressure']}, '4': {'name': 'high_temp', 'conditions': ['high_temperature']}, '5': {'name': 'sensor_fault', 'conditions': ['sensor_fault']}, '6': {'name': 'high_pressure_high_temp', 'conditions': ['high_pressure', 'high_temperature']}, '7': {'name': 'low_pressure_high_temp', 'conditions': ['low_pressure', 'high_temperature']}, '8': {'name': 'high_temp_sensor_fault', 'conditions': ['high_temperature', 'sensor_fault']}, '9': {'name': 'low_pressure_sensor_fault', 'conditions': ['low_pressure', 'sensor_fault']}, '10': {'name': 'low_pressure_high_temp_sensor_fault', 'conditions': ['low_pressure', 'high_temperature', 'sensor_fault']}, '11': {'name': 'high_pressure_sensor_fault', 'conditions': ['high_pressure', 'sensor_fault']}, '12': {'name': 'high_pressure_high_temp_2', 'conditions': ['high_pressure', 'high_temperature']}, '13': {'name': 'rapid_loss_sensor_fault', 'conditions': ['rapid_loss', 'sensor_fault']}, '14': {'name': 'rapid_loss_high_temp', 'conditions': ['rapid_loss', 'high_temperature']}, '15': {'name': 'rapid_loss_high_temp_sensor_fault', 'conditions': ['rapid_loss', 'high_temperature', 'sensor_fault']}}, 'protocol_alarms': {'ntsp': {'0': {'name': 'normal', 'conditions': []}, '1': {'name': 'rapid_loss', 'conditions': ['rapid_loss']}, '2': {'name': 'low_pressure', 'conditions': ['low_pressure']}, '3': {'name': 'high_pressure', 'conditions': ['high_pressure']}, '4': {'name': 'high_temp', 'conditions': ['high_temperature']}, '5': {'name': 'sensor_fault', 'conditions': ['sensor_fault']}, '6': {'name': 'high_pressure_high_temp', 'conditions': ['high_pressure', 'high_temperature']}, '7': {'name': 'low_pressure_high_temp', 'conditions': ['low_pressure', 'high_temperature']}, '8': {'name': 'high_temp_sensor_fault', 'conditions': ['high_temperature', 'sensor_fault']}, '9': {'name': 'low_pressure_sensor_fault', 'conditions': ['low_pressure', 'sensor_fault']}, '10': {'name': 'low_pressure_high_temp_sensor_fault', 'conditions': ['low_pressure', 'high_temperature', 'sensor_fault']}, '11': {'name': 'high_pressure_sensor_fault', 'conditions': ['high_pressure', 'sensor_fault']}, '12': {'name': 'high_pressure_high_temp_2', 'conditions': ['high_pressure', 'high_temperature']}, '13': {'name': 'rapid_loss_sensor_fault', 'conditions': ['rapid_loss', 'sensor_fault']}, '14': {'name': 'rapid_loss_high_temp', 'conditions': ['rapid_loss', 'high_temperature']}, '15': {'name': 'rapid_loss_high_temp_sensor_fault', 'conditions': ['rapid_loss', 'high_temperature', 'sensor_fault']}}, 'dtsp': {'0': {'name': 'normal', 'conditions': []}, '1': {'name': 'rapid_loss', 'conditions': ['rapid_loss']}, '2': {'name': 'low_pressure', 'conditions': ['low_pressure']}, '3': {'name': 'high_pressure', 'conditions': ['high_pressure']}, '4': {'name': 'high_temp', 'conditions': ['high_temperature']}, '5': {'name': 'sensor_fault', 'conditions': ['sensor_fault']}, '6': {'name': 'high_pressure_high_temp', 'conditions': ['high_pressure', 'high_temperature']}, '7': {'name': 'low_pressure_high_temp', 'conditions': ['low_pressure', 'high_temperature']}, '8': {'name': 'high_temp_sensor_fault', 'conditions': ['high_temperature', 'sensor_fault']}, '9': {'name': 'low_pressure_sensor_fault', 'conditions': ['low_pressure', 'sensor_fault']}, '10': {'name': 'low_pressure_high_temp_sensor_fault', 'conditions': ['low_pressure', 'high_temperature', 'sensor_fault']}, '11': {'name': 'high_pressure_sensor_fault', 'conditions': ['high_pressure', 'sensor_fault']}, '12': {'name': 'high_pressure_high_temp_2', 'conditions': ['high_pressure', 'high_temperature']}, '13': {'name': 'rapid_loss_sensor_fault', 'conditions': ['rapid_loss', 'sensor_fault']}, '14': {'name': 'rapid_loss_high_temp', 'conditions': ['rapid_loss', 'high_temperature']}, '15': {'name': 'rapid_loss_high_temp_sensor_fault', 'conditions': ['rapid_loss', 'high_temperature', 'sensor_fault']}}, 'zhiyun0300': {'0': {'name': 'normal', 'conditions': []}, '1': {'name': 'abnormal', 'conditions': ['abnormal']}, '2': {'name': 'abnormal', 'conditions': ['abnormal']}, '3': {'name': 'abnormal', 'conditions': ['abnormal']}, '4': {'name': 'abnormal', 'conditions': ['abnormal']}, '5': {'name': 'abnormal', 'conditions': ['abnormal']}}, 'stsp': {}, 'qq': {}}, 'low_alarm_protocols': ['ntsp', 'dtsp']}

def _number(value,minimum,maximum):
    if type(value) not in (str,int,float):return None
    if isinstance(value,str):
        value=value.strip()
        if re.fullmatch(r'[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)',value) is None:return None
    try:n=float(value)
    except (ValueError,OverflowError):return None
    return n if math.isfinite(n) and minimum<=n<=maximum else None

def _code(value):
    n=_number(value,0,255)
    return str(int(n)) if n is not None and n.is_integer() else None

def vehicle_health(raw, protocol, battery_mapping=None):
    """raw must be a single snapshot; explicit battery binding is optional and never inferred."""
    if type(raw) is not dict or protocol not in SPEC['protocols']:raise ValueError('Choose a supported raw protocol')
    mapping={} if battery_mapping is None else battery_mapping
    if type(mapping) is not dict or set(mapping)-set(SPEC['battery_mapping_keys']):raise ValueError('Invalid battery mapping')
    for k,v in mapping.items():
        if type(v) is not str or not v or len(v.encode())>128:raise ValueError('Invalid battery mapping value')
        if k.endswith('_field') and re.fullmatch(r'[A-Za-z][A-Za-z0-9_]*',v) is None:raise ValueError('Invalid battery source field')
    if ('voltage_field' in mapping)!=('voltage_unit' in mapping) or ('voltage_unit' in mapping and mapping['voltage_unit'] not in ('V','mV')):raise ValueError('Choose V or mV')
    warning_keys={'warning_field','warning_active','warning_normal'}
    if set(mapping)&warning_keys and (not warning_keys<=set(mapping) or mapping['warning_active']==mapping['warning_normal']):raise ValueError('Choose distinct explicit alarm values')
    tyres=[]
    for wheel in SPEC['wheels']:
        stsp=protocol=='stsp';pressure=None;source=None
        if stsp:source=wheel['stsp_pressure'];pressure=_number(raw.get(source),0,10);pressure=pressure*100 if pressure is not None else None
        elif wheel['kpa'] in raw:source=wheel['kpa'];pressure=_number(raw.get(source),0,1000)
        else:
            source=wheel['pressure'];unit=raw.get('tyreUnit','bar')
            unit=unit.strip().lower() if type(unit) is str else ''
            if unit in ('bar','kpa','psi'):
                scale={'bar':100,'kpa':1,'psi':6.894757293168}[unit];n=_number(raw.get(source),0,1000/scale);pressure=n*scale if n is not None else None
        temperature_source=wheel['stsp_temperature'] if stsp else wheel['temperature']
        temperature=_number(raw.get(temperature_source),-60,150)
        alarm_source=None if stsp else wheel['alarm'];low_source=None if stsp else wheel['low_alarm']
        code=_code(raw.get(alarm_source));entry=SPEC['protocol_alarms'][protocol].get(code)
        conditions=list(entry['conditions']) if entry else []
        low=_code(raw.get(low_source)) if protocol in SPEC['low_alarm_protocols'] else None;low_warning={'0':False,'1':True,'2':True}.get(low)
        if low=='1' and 'abnormal' not in conditions:conditions.append('abnormal')
        if low=='2' and 'low_pressure' not in conditions:conditions.append('low_pressure')
        warning=True if (entry and code!='0') or low_warning is True else False if entry and code=='0' else None
        tyres.append({'position':wheel['position'],'pressure_kpa':pressure,'temperature_c':temperature,'pressure_source':source,'temperature_source':temperature_source,
          'alarm_source':alarm_source,'alarm_raw':raw.get(alarm_source),'alarm_code':code,'alarm_name':entry['name'] if entry else 'unknown','conditions':conditions,'warning':warning,
          'low_alarm_source':low_source,'low_alarm_raw':raw.get(low_source),'low_pressure_warning':low_warning,'status':'warning' if warning is True else 'normal' if warning is False else 'unknown'})
    voltage=_number(raw.get(mapping.get('voltage_field')),0,32000 if mapping.get('voltage_unit')=='mV' else 32)
    if voltage is not None and mapping.get('voltage_unit')=='mV':voltage/=1000
    soc=_number(raw.get(mapping.get('soc_field')),0,100)
    w=raw.get(mapping.get('warning_field'));n=_number(w,-9007199254740991,9007199254740991)
    token=w.strip() if type(w) is str else str(int(n)) if n is not None and n.is_integer() else None
    battery_warning= True if token is not None and token==mapping.get('warning_active') else False if token is not None and token==mapping.get('warning_normal') else None
    battery={'mapping_configured':bool(mapping),'voltage_v':voltage,'soc_percent':soc,'low_voltage_warning':battery_warning,'status':'warning' if battery_warning is True else 'normal' if battery_warning is False else 'unknown','source_fields':dict(mapping),'reason':'unmapped' if not mapping else 'explicit_mapping'}
    warnings=[w['warning'] for w in tyres]
    return {'schema_version':1,'protocol':protocol,'tyres':tyres,'tyre_warning':True if True in warnings else False if all(w is False for w in warnings) else None,'low_voltage_battery':battery}
