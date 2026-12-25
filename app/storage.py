import os
from .db import conn

def pqms_config():
 try:
  with conn() as c:values={r["key"]:r["value"] for r in c.execute("SELECT key,value FROM settings_store WHERE key IN ('pqms_url','pqms_token')")}
 except __import__('sqlite3').OperationalError:values={}
 return {"url":values.get("pqms_url") or os.getenv("PQMS_URL", ""),"token":values.get("pqms_token") or os.getenv("PQMS_API_TOKEN", "")}

SETTING_TYPES={"max_video_minutes":int,"max_requests_per_guest":int,"search_cache_hours":int,"search_min_length":int,"search_results":int,"youtube_search_daily_limit":int,"youtube_search_warning_at":int,"youtube_search_hard_stop_at":int,"base_playlist_recent_exclude":int,"queue_prefetch_interval":float,"youtube_api_key":str,"tz":str}
def list_tvs(enabled_only=False):
 cfg=pqms_config()
 return [{'id':'pqms','name':'PartyQueue MediaServer (HLS)','enabled':1,'backend':'mediaserver'}] if cfg['url'] and cfg['token'] else []
def default_tv():return 'pqms' if list_tvs() else None
def all_settings():
 with conn() as c:raw={r['key']:r['value'] for r in c.execute('SELECT key,value FROM settings_store')}
 out={}
 for k,t in SETTING_TYPES.items():
  if k in raw:
   try:out[k]=t(raw[k])
   except:out[k]=raw[k]
 return out
def set_settings(v):

   # Altlasten aus früheren Versionen ignorieren
   v = {
      k: x
      for k, x in v.items()
      if k in SETTING_TYPES
   }

   with conn() as c:
      for k, x in v.items():
         c.execute(
            'INSERT INTO settings_store(key,value) VALUES(?,?) '
            'ON CONFLICT(key) DO UPDATE SET value=excluded.value',
            (k, str(SETTING_TYPES[k](x)))
         )

   return all_settings()
def apply_runtime_settings(s):
 for k,v in all_settings().items():setattr(s,k,v)
def get_tv(i):
 return next((x for x in list_tvs() if x['id']==i),None)
