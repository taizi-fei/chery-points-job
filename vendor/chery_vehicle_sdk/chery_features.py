"""Pure permission-channel evidence; never determines hardware or executes requests."""
from .capabilities import integer_code
import re
_SPEC={'sunroof': {'remote': ['209'], 'stsp_remote': ['00714'], 'ble': ['1130'], 'remote_actions': {'open': '20901', 'vent': '20902', 'close': '20903'}, 'ble_actions': {'open': '113001', 'vent': '113002', 'close': '113003'}, 'sdk_platforms': ['0', '2']}, 'electric_tailgate': {'remote': ['207'], 'stsp_remote': ['00717'], 'ble': ['1127'], 'remote_actions': {'open': '20701', 'close': '20702'}, 'ble_actions': {}, 'sdk_platforms': ['0', '1', '2']}, 'trunk_unlock': {'remote': ['20502'], 'stsp_remote': [], 'ble': ['100902'], 'remote_actions': {}, 'ble_actions': {}, 'sdk_platforms': []}}
def _code(value):
    if isinstance(value,str):return value if re.fullmatch('[0-9]+',value) else None
    return integer_code(value)

def _presence(value):
    if not isinstance(value,str) or len(value.encode())>256 or any(ord(c)<32 or ord(c)==127 for c in value):return None
    return bool(value.strip()) and value.strip()!='0'
def _or(a,b):return True if a is True or b is True else False if a is False and b is False else None

def chery_features(vehicle,permissions=None):
    if not isinstance(vehicle,dict):raise ValueError('Expected selected vehicle metadata')
    platform=_code(vehicle.get('platform'));platform=platform if platform in ('0','1','2') else None
    stsp=platform=='2';rows=permissions.get('funs') if stsp and isinstance(permissions,dict) else permissions if not stsp else None
    valid=platform is not None and isinstance(rows,list) and 0<len(rows)<=4096;ids=[]
    if valid:
        for row in rows:
            raw=row.get('cmdCode' if stsp else 'id') if isinstance(row,dict) else None
            code=raw if stsp and isinstance(raw,str) and re.fullmatch('[A-Za-z0-9]+',raw) else _code(raw) if not stsp else None
            if code is None or code in ids:valid=False;break
            ids.append(code)
    def listed(codes,available=True):return any(code in ids for code in codes) if valid and available and codes else None
    features={}
    for name,s in _SPEC.items():
        rc=s['stsp_remote'] if stsp else s['remote'];bc=[] if stsp else s['ble'];remote=listed(rc);ble=listed(bc,not stsp)
        features[name]={'remote_permission_codes':rc.copy(),'ble_permission_codes':bc.copy(),'remote_listed':remote,'ble_listed':ble,'any_channel_listed':_or(remote,ble),
            'remote_actions':{k:listed([v],not stsp) for k,v in s['remote_actions'].items()},'ble_actions':{k:listed([v],not stsp) for k,v in s['ble_actions'].items()},
            'remote_sdk_supported':platform in s['sdk_platforms'] if platform is not None else None,'ble_sdk_supported':False,'hardware':None,'executable':None}
    kind=_code(vehicle.get('sunroofType'));dk=_code(vehicle.get('dkType'));address=_presence(vehicle.get('bleMac'));host=_presence(vehicle.get('hostName'));version=_code(vehicle.get('dkVersion'))
    bluetooth={'dk_type':dk,'dk_version':version,'address_present':address,'host_present':host,'configuration_present':_or(dk!='0' if dk is not None else None,address),
        'hardware':None,'account_authorized':None,'device_registered':None,'key_active':None,'protocol_lookup_ready':False}
    return {'schema_version':1,'platform':platform,'permission_source':('stsp_funs' if stsp else 'id_list') if valid else 'unknown','permissions_valid':valid,'features':features,
        'vehicle_configuration':{'sunroof_type':kind,'sunroof_kind':{'0':'electric','1':'panoramic'}.get(kind,'unknown'),'bluetooth_key':bluetooth}}
