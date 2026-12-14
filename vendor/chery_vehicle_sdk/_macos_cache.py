"""Store the validation session in the current user's macOS login Keychain.
Uses Security.framework directly: no credential values in shell arguments or logs.
"""
import ctypes as C
import ctypes.util
import json
import hashlib
from pathlib import Path

_SERVICE='local.chery.vehicle.sdk.v1'
_ACCOUNT=b'current-session'
sec=C.CDLL('/System/Library/Frameworks/Security.framework/Security')
cf=C.CDLL('/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation')
sec.SecKeychainFindGenericPassword.argtypes=[C.c_void_p,C.c_uint32,C.c_char_p,C.c_uint32,C.c_char_p,C.POINTER(C.c_uint32),C.POINTER(C.c_void_p),C.POINTER(C.c_void_p)]
sec.SecKeychainFindGenericPassword.restype=C.c_int32
sec.SecKeychainAddGenericPassword.argtypes=[C.c_void_p,C.c_uint32,C.c_char_p,C.c_uint32,C.c_char_p,C.c_uint32,C.c_void_p,C.POINTER(C.c_void_p)]
sec.SecKeychainAddGenericPassword.restype=C.c_int32
sec.SecKeychainItemModifyAttributesAndData.argtypes=[C.c_void_p,C.c_void_p,C.c_uint32,C.c_void_p]
sec.SecKeychainItemModifyAttributesAndData.restype=C.c_int32
sec.SecKeychainItemDelete.argtypes=[C.c_void_p];sec.SecKeychainItemDelete.restype=C.c_int32
sec.SecKeychainItemFreeContent.argtypes=[C.c_void_p,C.c_void_p];sec.SecKeychainItemFreeContent.restype=C.c_int32
cf.CFRelease.argtypes=[C.c_void_p]
class CacheError(Exception):pass

def _find(service):
 s=service.encode();size=C.c_uint32();data=C.c_void_p();item=C.c_void_p()
 status=sec.SecKeychainFindGenericPassword(None,len(s),s,len(_ACCOUNT),_ACCOUNT,C.byref(size),C.byref(data),C.byref(item))
 if status==-25300:return None,None
 if status:raise CacheError(f'macOS Keychain status {status}')
 try:return C.string_at(data,size.value),item
 finally:
  if data:sec.SecKeychainItemFreeContent(None,data)

def load(service=_SERVICE):
 raw,item=_find(service)
 if raw is None:return None
 try:
  value=json.loads(raw)
  if value.get('version')!=1:raise CacheError('Unsupported cache version')
  return value
 finally:cf.CFRelease(item)

def store(value,service=_SERVICE):
 # The caller supplies a strict session whitelist; passwords are never accepted.
 forbidden={'password','passwd','verificationCode','captcha'}
 def check(v):
  if isinstance(v,dict):
   if forbidden.intersection(v):raise CacheError('Password/code caching is prohibited')
   for x in v.values():check(x)
  elif isinstance(v,list):
   for x in v:check(x)
 check(value)
 raw=json.dumps(dict(value,version=1),ensure_ascii=False,separators=(',',':')).encode()
 old,item=_find(service)
 try:
  if item:status=sec.SecKeychainItemModifyAttributesAndData(item,None,len(raw),raw)
  else:
   item=C.c_void_p();s=service.encode();status=sec.SecKeychainAddGenericPassword(None,len(s),s,len(_ACCOUNT),_ACCOUNT,len(raw),raw,C.byref(item))
  if status:raise CacheError(f'macOS Keychain status {status}')
 finally:
  if item:cf.CFRelease(item)

def clear(service=_SERVICE):
 raw,item=_find(service)
 if item:
  try:
   status=sec.SecKeychainItemDelete(item)
   if status:raise CacheError(f'macOS Keychain status {status}')
  finally:cf.CFRelease(item)
