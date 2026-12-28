import os
import asyncio,csv,html,io,json,logging,random,secrets,time
from xml.sax.saxutils import escape as xml_escape
from collections import deque
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional,Any
from datetime import datetime,timezone
from zoneinfo import ZoneInfo
import httpx
from fastapi import FastAPI,Header,HTTPException,WebSocket,WebSocketDisconnect,UploadFile,File,Request
from fastapi.responses import FileResponse,HTMLResponse,PlainTextResponse,StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet,ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Table,TableStyle,PageBreak
from .config import settings
from .db import conn,init_db
from .storage import pqms_config,list_tvs,default_tv,all_settings,set_settings,apply_runtime_settings
from .youtube import video_id,details,search,playlist,quota
clients=set();locks={};pb={};guard={};idle={};play_pending={};rest_unavailable_since={};sync_recovery={};queue_recovery_after={};natural_end_pending={}
def devices(enabled_only=True):return list_tvs(enabled_only)
log=logging.getLogger('partyqueue.playback');diag=deque(maxlen=500);diag_seq=0
def debug_event(kind,tv=None,**data):
 global diag_seq
 diag_seq+=1
 event={'seq':diag_seq,'time':datetime.now(ZoneInfo(settings.tz)).isoformat(timespec='milliseconds'),'kind':kind,'tv':tv,**data}
 diag.append(event);log.info('[PLAYBACK_DEBUG] %s',json.dumps(event,ensure_ascii=False,default=str));return event
def current_diag():
 return {'pqms': {'name':'PartyQueue MediaServer (HLS)','state':pqms_snapshot.get('current'),'position':pqms_snapshot.get('play_position_seconds',0)}}
class Add(BaseModel):video_id:Optional[str]=None;url:Optional[str]=None;requested_by:str='Gast';guest_id:str='';target_tv:Optional[str]=None
class Auth(BaseModel):password:str
class Tv(BaseModel):target_tv:str
class QueueReorder(BaseModel):target_tv:str;ids:list[int]
class Vote(BaseModel):guest_id:str
class PartyPatch(BaseModel):name:Optional[str]=None;playlist_id:Optional[int]=None;allowed_devices:Optional[list[str]]=None;default_tv:Optional[str]=None;request_limit:Optional[int]=None;repeat_window:Optional[int]=None;queue_locked:Optional[bool]=None;upvote_sort:Optional[bool]=None;playlist_enabled:Optional[bool]=None;sync_mode:Optional[bool]=None
class PlaylistCreate(BaseModel):name:str
class PlaylistRename(BaseModel):name:str
class PlaylistClone(BaseModel):name:str
class PlaylistAdd(BaseModel):playlist_id:int;video_id:Optional[str]=None;url:Optional[str]=None;history_id:Optional[int]=None
class PlaylistImport(BaseModel):playlist_id:int;playlist:str
class PlaylistReorder(BaseModel):playlist_id:int;ids:list[int]
class PlaylistBulk(BaseModel):source_playlist_id:int;target_playlist_id:int;item_ids:list[int];mode:str='copy'
class PlaylistItemPatch(BaseModel):enabled:bool
class RuntimeSettingsPatch(BaseModel):
 values:dict
class PartyCreate(BaseModel):
 name:str
 clone_current:bool=False
 playlist_id:Optional[int]=None
 allowed_devices:Optional[list[str]]=None
 default_tv:Optional[str]=None
 request_limit:Optional[int]=None
 repeat_window:Optional[int]=None
 upvote_sort:Optional[bool]=None
 playlist_enabled:Optional[bool]=None
 sync_mode:Optional[bool]=None
def au(x):
 if not secrets.compare_digest(x or'',settings.admin_password):raise HTTPException(401,'Nicht autorisiert')
def party():
 with conn() as c:r=c.execute('SELECT * FROM parties WHERE active=1 ORDER BY id DESC LIMIT 1').fetchone();return dict(r) if r else None
def allow(p):return ['pqms']
def tvok(x,p):
 x=x or 'pqms'
 if x!='pqms':raise HTTPException(403,'Abspieler nicht freigegeben')
 return x
def pub(p):return {**p,'default_tv':'pqms','allowed_devices':devices()}
async def state():
 p=party()
 with conn() as c:
  pls=[dict(r) for r in c.execute('SELECT p.*,COUNT(i.id) item_count FROM playlists p LEFT JOIN playlist_items i ON i.playlist_id=p.id GROUP BY p.id ORDER BY p.name')]
  if not p:return {'party':None,'devices':[],'all_devices':devices(),'playlists':pls,'queue':[],'current':{},'history':[],'playback':{},'quota':quota(),'theme':theme_config()}
  q=[dict(r) for r in c.execute("SELECT queue.*,(SELECT COUNT(*) FROM hype_votes hv WHERE hv.queue_id=queue.id) hypes FROM queue WHERE party_id=? AND status='queued' ORDER BY CASE WHEN source='base' THEN 1 ELSE 0 END,admin_priority DESC,CASE WHEN ?=1 THEN votes END DESC,position,id",(p['id'],p['upvote_sort']))];cu=[dict(r) for r in c.execute("SELECT queue.*,(SELECT COUNT(*) FROM hype_votes hv WHERE hv.queue_id=queue.id) hypes FROM queue WHERE party_id=? AND status='playing'",(p['id'],))];hi=[dict(r) for r in c.execute("SELECT queue.*,(SELECT COUNT(*) FROM hype_votes hv WHERE hv.queue_id=queue.id) hypes FROM queue WHERE party_id=? AND status IN ('played','skipped') ORDER BY finished_at DESC LIMIT 100",(p['id'],))]
 cm={x['target_tv']:x for x in cu};now=time.monotonic();play={}
 media_current=pqms_snapshot.get('current')
 if media_current and (not cm.get('pqms') or cm['pqms']['video_id']!=media_current):
  matching=next((x for x in q if x['video_id']==media_current and x['target_tv']=='pqms'),None)
  if matching:cm['pqms']=matching
 if cm.get('pqms') and pqms_snapshot.get('current')==cm['pqms']['video_id']:
  actual=float(pqms_snapshot.get('play_duration_seconds') or 0)
  if actual:cm['pqms']={**cm['pqms'],'duration_seconds':actual}

  # MediaServer status is polled separately; state() stays fast and never blocks on HTTP.
 for tv,x in pb.items():
  pos=x['media_position']+(max(0,now-x['received']) if x['state']=='playing' else 0);du=float(x.get('duration') or cm.get(tv,{}).get('duration_seconds') or 0);play[tv]={**x,'media_position':min(pos,du) if du else pos}
 if pqms_enabled('pqms'):
    media=pqms_snapshot.copy()
    if media:
     current_id=media.get('current');play['pqms']={'state':'playing' if current_id else 'preparing','media_position':media.get('play_position_seconds',0),'duration':media.get('play_duration_seconds',0),'received':now,'source':'mediaserver'}
     for item in q:
      if item['target_tv']=='pqms':item['media_preparation']=media.get('items',{}).get(item['video_id'],{})
 return {'party':pub(p),'devices':pub(p)['allowed_devices'],'all_devices':devices(),'playlists':pls,'queue':q,'current':cm,'history':hi,'playback':play,'quota':quota(),'mediaserver':pqms_snapshot.copy() if pqms_enabled('pqms') else None,'theme':theme_config()}
async def cast():
 s=await state();dead=[]
 for w in clients:
  try:await w.send_json(s)
  except:dead.append(w)
 for w in dead:clients.discard(w)
def select_queue_candidates(c,p,queue_tv,count=1,exclude_video_id=''):
 return [dict(r) for r in c.execute("SELECT * FROM queue WHERE party_id=? AND target_tv=? AND status='queued' AND video_id<>? ORDER BY admin_priority DESC,CASE WHEN source='base' THEN 1 ELSE 0 END,CASE WHEN ?=1 THEN votes END DESC,position,id LIMIT ?",(p['id'],queue_tv,exclude_video_id,p['upvote_sort'],count))]
def shuffle_available(c,p,tv,excluded):
    """Reserve only unplayed titles in the current persistent shuffle cycle."""
    pid=p['playlist_id']; party_id=p['id']
    items=[dict(r) for r in c.execute('SELECT * FROM playlist_items WHERE playlist_id=? AND enabled=1 ORDER BY position,id',(pid,))]
    if not items:return []
    row=c.execute('SELECT playlist_id,cycle FROM base_shuffle_state WHERE party_id=?',(party_id,)).fetchone()
    if not row or row['playlist_id']!=pid:
        c.execute('INSERT INTO base_shuffle_state(party_id,playlist_id,cycle) VALUES(?,?,1) ON CONFLICT(party_id) DO UPDATE SET playlist_id=excluded.playlist_id,cycle=1',(party_id,pid))
        cycle=1
    else:cycle=row['cycle']
    played={r['video_id'] for r in c.execute('SELECT video_id FROM base_shuffle_played WHERE party_id=? AND playlist_id=? AND cycle=?',(party_id,pid,cycle))}
    all_ids={x['video_id'] for x in items}
    if all_ids.issubset(played):
        cycle+=1
        c.execute('UPDATE base_shuffle_state SET cycle=? WHERE party_id=?',(cycle,party_id))
        played=set()
        debug_event('BASE_SHUFFLE_NEW_CYCLE',tv,party_id=party_id,playlist_id=pid,cycle=cycle)
    reserved={r['video_id'] for r in c.execute("SELECT video_id FROM queue WHERE party_id=? AND target_tv=? AND status IN ('queued','playing')",(party_id,tv))}
    candidates=[x for x in items if x['video_id'] not in played and x['video_id'] not in excluded and x['video_id'] not in reserved]
    random.shuffle(candidates)
    recent=[r['video_id'] for r in c.execute("SELECT video_id FROM queue WHERE party_id=? AND target_tv=? AND status='played' ORDER BY finished_at DESC,id DESC LIMIT ?",(party_id,tv,max(0,int(p.get('repeat_window') or 20))))]
    rank={vid:i for i,vid in enumerate(recent)}
    candidates.sort(key=lambda x:(x['video_id'] in rank,-rank.get(x['video_id'],0)))
    return candidates

def shuffle_mark_played(c,p,tv,video_id):
    if not p.get('playlist_id') or not video_id:return
    if not c.execute('SELECT 1 FROM playlist_items WHERE playlist_id=? AND enabled=1 AND video_id=?',(p['playlist_id'],video_id)).fetchone():return
    row=c.execute('SELECT cycle,playlist_id FROM base_shuffle_state WHERE party_id=?',(p['id'],)).fetchone()
    if not row or row['playlist_id']!=p['playlist_id']:
        c.execute('INSERT INTO base_shuffle_state(party_id,playlist_id,cycle) VALUES(?,?,1) ON CONFLICT(party_id) DO UPDATE SET playlist_id=excluded.playlist_id,cycle=1',(p['id'],p['playlist_id']))
        cycle=1
    else:cycle=row['cycle']
    c.execute('INSERT OR IGNORE INTO base_shuffle_played(party_id,playlist_id,cycle,video_id) VALUES(?,?,?,?)',(p['id'],p['playlist_id'],cycle,video_id))
    # A guest request may have superseded a prepared base candidate.
    c.execute("DELETE FROM queue WHERE party_id=? AND target_tv=? AND status='queued' AND source='base' AND video_id=?",(p['id'],tv,video_id))
    debug_event('BASE_SHUFFLE_PLAYED',tv,party_id=p['id'],video_id=video_id,cycle=cycle)

def choose_ready_candidate(candidates,states,tv,full_only=True):
    ready={'READY_FULL'} if full_only else {'READY_FULL','READY_PARTIAL'}
    if not candidates:return None
    first=candidates[0]
    if states.get(first['video_id'],{}).get('state') in ready:return first
    fallback=next((r for r in candidates if states.get(r['video_id'],{}).get('state') in ready),None)
    # Protect a waiting guest request from being overtaken by base filler.
    if first.get('source')=='request' and fallback and fallback.get('source')=='base':
        debug_event('PQMS_REQUEST_WAITING',tv,video_id=first['video_id'],state=states.get(first['video_id'],{}).get('state'),ready_base=fallback['video_id'])
        return None
    return fallback

def ensure_queue_candidates(queue_tv,count=2):
 p=party()
 if not p:return []
 with conn() as c:
  playing=c.execute("SELECT video_id FROM queue WHERE party_id=? AND target_tv=? AND status='playing' ORDER BY id LIMIT 1",(p['id'],queue_tv)).fetchone()
  playing_video_id=playing['video_id'] if playing else ''
  rows=select_queue_candidates(c,p,queue_tv,count,playing_video_id)
  # Only unused, distinct base titles may fill the preparation window.
  # A short playlist must never cause an unbounded retry loop.
  if len(rows)<count and p['playlist_enabled'] and p['playlist_id']:
   excluded={playing_video_id}|{r['video_id'] for r in rows}
   available=shuffle_available(c,p,queue_tv,excluded)
   if not available and playing and p['playlist_id']:
    state=c.execute('SELECT cycle FROM base_shuffle_state WHERE party_id=?',(p['id'],)).fetchone()
    if state:
     played={r['video_id'] for r in c.execute('SELECT video_id FROM base_shuffle_played WHERE party_id=? AND playlist_id=? AND cycle=?',(p['id'],p['playlist_id'],state['cycle']))}
     items=[dict(r) for r in c.execute('SELECT * FROM playlist_items WHERE playlist_id=? AND enabled=1',(p['playlist_id'],))]
     remaining={x['video_id'] for x in items}-played
     # Only the currently playing final track is left. Prepare the next bag now.
     if remaining=={playing_video_id}:
      recent=[r['video_id'] for r in c.execute("SELECT video_id FROM queue WHERE party_id=? AND target_tv=? AND status IN ('played','playing') ORDER BY COALESCE(finished_at,started_at) DESC,id DESC LIMIT ?",(p['id'],queue_tv,max(0,int(p.get('repeat_window') or 20))))]
      rank={vid:i for i,vid in enumerate(recent)}
      available=[x for x in items if x['video_id'] not in excluded]
      random.shuffle(available)
      available.sort(key=lambda x:(x['video_id'] in rank,-rank.get(x['video_id'],0)))
      debug_event('BASE_SHUFFLE_NEXT_CYCLE_PREFETCH',queue_tv,party_id=p['id'],cycle=state['cycle']+1,candidates=len(available))
   for b in available[:count-len(rows)]:
    k=c.execute("INSERT INTO queue(video_id,title,channel,thumbnail,duration_seconds,requested_by,target_tv,position,source,status,party_id,playlist_id) VALUES(?,?,?,?,?,'Grundplaylist',?,0,'base','queued',?,?)",(b['video_id'],b['title'],b['channel'],b['thumbnail'],b['duration_seconds'],queue_tv,p['id'],p['playlist_id']))
    row=dict(c.execute('SELECT * FROM queue WHERE id=?',(k.lastrowid,)).fetchone());rows.append(row)
    debug_event('BASE_PREFETCH_CANDIDATE_CREATED',queue_tv,queue_id=row['id'],video_id=row['video_id'],title=row['title'])
  return rows

def playing_item(tv_id):
 p=party()
 if not p:return None
 queue_tv=p['default_tv'] if p.get('sync_mode') and tv_id in allow(p) else tv_id
 with conn() as c:r=c.execute("SELECT * FROM queue WHERE party_id=? AND target_tv=? AND status='playing' ORDER BY id LIMIT 1",(p['id'],queue_tv)).fetchone()
 return dict(r) if r else None


async def prefetch_party_queue():
 if party_transitioning:return
 p=party()
 if not p:return
 queue_tv=p['default_tv']
 if pqms_enabled(queue_tv):
  rows=ensure_queue_candidates(queue_tv,20)
  known=pqms_snapshot.get('items',{})
  for row in rows:
   if known.get(row['video_id'],{}).get('state') not in (None,'PLAYED','SKIPPED','EVICTED'):continue
   try:await pqms_request('/api/queue',{'url':'https://www.youtube.com/watch?v='+row['video_id']})
   except Exception as exc:debug_event('PQMS_PREFETCH_FAILED',queue_tv,video_id=row['video_id'],error=repr(exc))
  try:
   status=await pqms_request('/api/status',method='GET')
   pending=status.get('pending_order',[])
   items=status.get('items',{})
   ready_base=sum(1 for r in rows if r['source']=='base' and items.get(r['video_id'],{}).get('state') in ('READY_FULL','READY_PARTIAL'))
   base_rescue=[r['video_id'] for r in rows if r['source']=='base' and items.get(r['video_id'],{}).get('state') not in ('READY_FULL','READY_PARTIAL','UNAVAILABLE','FAILED','AUTH_REQUIRED')][:max(0,2-ready_base)]
   wanted=base_rescue+[r['video_id'] for r in rows]
   order=list(dict.fromkeys([x for x in wanted if x in pending]+pending))
   if order!=pending:await pqms_request('/api/queue/order',{'ids':order},method='PUT')
  except httpx.HTTPStatusError as exc:
     if exc.response.status_code!=400:debug_event('PQMS_ORDER_SYNC_FAILED',queue_tv,error=repr(exc))
  except Exception as exc:debug_event('PQMS_ORDER_SYNC_FAILED',queue_tv,error=repr(exc))
  return



PQMS_TARGET_TV='pqms'
party_transition_lock=asyncio.Lock()
party_transitioning=False
def pqms_url():return pqms_config()['url'].rstrip('/')
def pqms_token():return pqms_config()['token']
async def pqms_status():
 url=pqms_url()
 if not url:return {}
 async with httpx.AsyncClient(timeout=4.0) as client:
  r=await client.get(url+'/api/status');r.raise_for_status();return r.json()


def pqms_enabled(tv):
 return bool(pqms_url() and pqms_token() and tv=='pqms')

async def pqms_flush():
 global next_commit
 next_commit=None
 pqms_commit_window_logged.clear();pqms_commit_no_ready_logged.clear()
 if not pqms_enabled('pqms'):return
 try:
  result=await pqms_request('/api/flush',{},timeout=40.0)
  if not result.get('ok') or result.get('current') is not None or result.get('pending_order'):
   raise RuntimeError('MediaServer hat den Flush nicht bestaetigt')
  pqms_snapshot.clear();pqms_missing_since.clear();pqms_recovery_cooldown.clear()
  debug_event('PQMS_FLUSH_OK','pqms')
 except Exception as exc:
  debug_event('PQMS_FLUSH_FAILED','pqms',error=repr(exc))
  raise HTTPException(502,'MediaServer-Flush fehlgeschlagen. Party bleibt unveraendert.') from exc

async def pqms_request(path, payload=None, method="POST", timeout=8.0):
 import httpx
 async with httpx.AsyncClient(timeout=timeout) as client:
  r=await client.request(method,pqms_url()+path,json=payload,headers={'X-API-Key':pqms_token()})
  r.raise_for_status()
  return r.json()

async def pqms_play(x):
 vid=x['video_id']
 await pqms_request('/api/queue',{'url':'https://www.youtube.com/watch?v='+vid})
 await pqms_request('/api/play',{'id':vid})

pqms_snapshot={}
next_commit=None
pqms_commit_window_logged=set()
pqms_commit_no_ready_logged=set()
pqms_missing_since={}
pqms_recovery_cooldown={}
async def pqms_commit_if_due(status, p, row):
 global next_commit
 if not row or status.get('current')!=row['video_id']:
  return
 duration=float(status.get('play_duration_seconds') or 0)
 position=float(status.get('play_position_seconds') or 0)
 remaining=duration-position
 if not duration or not 0 < remaining <= 10:
  return
 if next_commit and next_commit.get('current')==row['video_id'] and next_commit.get('party_id')==p['id']:
  return
 # Log once per playing title, not on every 2-second poll.
 key=(p['id'],row['video_id'])
 if key not in pqms_commit_window_logged:
  pqms_commit_window_logged.add(key)
  debug_event('PQMS_NEXT_COMMIT_WINDOW','pqms',current=row['video_id'],remaining=round(remaining,2),duration=duration,position=position)
 candidates=ensure_queue_candidates('pqms',20)
 states=status.get('items',{})
 selected=choose_ready_candidate(candidates,states,'pqms')
 if not selected:
  if key not in pqms_commit_no_ready_logged:
   pqms_commit_no_ready_logged.add(key)
   debug_event('PQMS_NEXT_COMMIT_NO_READY','pqms',current=row['video_id'],candidates=len(candidates))
  return
 debug_event('PQMS_SELECTION_DECISION','pqms',selected=selected['video_id'],source=selected.get('source'),candidates=[{'id':r['id'],'source':r.get('source'),'state':states.get(r['video_id'],{}).get('state')} for r in candidates[:20]])
 try:
  await pqms_request('/api/next/commit',{'current':row['video_id'],'next':selected['video_id']})
  next_commit={'party_id':p['id'],'current':row['video_id'],'queue_id':selected['id'],'next':selected['video_id']}
  debug_event('PQMS_NEXT_COMMITTED','pqms',current=row['video_id'],next=selected['video_id'],queue_id=selected['id'],remaining=round(remaining,2))
 except Exception as exc:
  debug_event('PQMS_NEXT_COMMIT_FAILED','pqms',current=row['video_id'],next=selected['video_id'],error=repr(exc))

async def pqms_reconcile_current(status, p):
 """Reconcile an authorized automatic transition using actual server current ID."""
 global next_commit
 current=status.get('current')
 if not current or party_transitioning:return False
 with conn() as c:
  existing=c.execute("SELECT id,video_id FROM queue WHERE party_id=? AND target_tv='pqms' AND status='playing' ORDER BY id LIMIT 1",(p['id'],)).fetchone()
  if existing and existing['video_id']==current:return False
  successor=c.execute("SELECT id,video_id FROM queue WHERE party_id=? AND target_tv='pqms' AND status='queued' AND video_id=? ORDER BY id LIMIT 1",(p['id'],current)).fetchone()
  if not successor:return False
  # A server-selected transition must have been authorized by this party.
  if not next_commit or next_commit['party_id']!=p['id'] or next_commit['next']!=current or next_commit['queue_id']!=successor['id']:
   return False
  if existing and existing['video_id']!=next_commit['current']:return False
  if existing:
   c.execute("UPDATE queue SET status='played',finished_at=CURRENT_TIMESTAMP WHERE id=? AND status='playing'",(existing['id'],))
   shuffle_mark_played(c,p,'pqms',existing['video_id'])
  updated=c.execute("UPDATE queue SET status='playing',started_at=CURRENT_TIMESTAMP WHERE id=? AND status='queued'",(successor['id'],)).rowcount
 if not updated:return False
 next_commit=None
 debug_event('PQMS_NEXT_ACTIVATED','pqms',video_id=current,queue_id=successor['id'],reconciled=True)
 await cast()
 return True

async def pqms_monitor():
 import httpx
 while True:
  if party_transitioning:
   await asyncio.sleep(.2);continue
  try:
   if pqms_enabled('pqms'):
    async with httpx.AsyncClient(timeout=5.0) as client:
     r=await client.get(pqms_url()+'/api/status');r.raise_for_status();state=r.json()
    pqms_snapshot.clear();pqms_snapshot.update(state)
    await cast()
    p=party()
    if p:
     await pqms_reconcile_current(state,p)
     with conn() as c:
      row=c.execute("SELECT id,video_id,started_at FROM queue WHERE party_id=? AND target_tv=? AND status='playing'",(p['id'],PQMS_TARGET_TV)).fetchone()
     blocked=[vid for vid,item in state.get('items',{}).items() if item.get('state') in ('UNAVAILABLE','AUTH_REQUIRED')]
     if blocked:
      with conn() as c:
       for vid in blocked:
        c.execute("UPDATE queue SET status='skipped',finished_at=CURRENT_TIMESTAMP WHERE party_id=? AND target_tv='pqms' AND status='queued' AND video_id=?",(p['id'],vid))
     if not row:
      pqms_missing_since.clear()
      if state.get('current') is None and state.get('requested') is None:
       await nxt(PQMS_TARGET_TV)
     else:
      vid=row['video_id'];item=state.get('items',{}).get(vid);item_state=(item or {}).get('state')
      if item_state in ('PLAYED','FAILED','UNAVAILABLE','AUTH_REQUIRED','SKIPPED'):
       pqms_missing_since.pop(vid,None)
       await done(PQMS_TARGET_TV,'played' if item_state=='PLAYED' else 'skipped' if item_state=='SKIPPED' else 'failed','pqms_monitor')
      elif state.get('current')==vid or state.get('requested')==vid or state.get('selected')==vid:
       pqms_missing_since.pop(vid,None)
       # Commit the next prepared title during the final playback window.
       if state.get('current')==vid:
        await pqms_commit_if_due(state,p,row)
      else:
       now=time.monotonic();since=pqms_missing_since.setdefault(vid,now)
       # Allow normal transitions, preparation and delayed status snapshots to settle.
       if now-since>=15 and now>=pqms_recovery_cooldown.get(vid,0):
        pqms_recovery_cooldown[vid]=now+30
        debug_event('PQMS_ORPHAN_RECOVERY',PQMS_TARGET_TV,video_id=vid,media_current=state.get('current'),media_requested=state.get('requested'),media_state=item_state,missing_seconds=round(now-since,1))
        # A ready title may have lost its request. Retry only if MediaServer is idle.
        if state.get('current') is None and state.get('requested') is None and item_state in ('READY_FULL','READY_PARTIAL','PENDING','DOWNLOADING','RESOLVING','PREPARING'):
         try:
          await pqms_request('/api/play',{'id':vid})
          debug_event('PQMS_ORPHAN_REREQUESTED',PQMS_TARGET_TV,video_id=vid)
          pqms_missing_since.pop(vid,None)
         except Exception as exc:
          debug_event('PQMS_ORPHAN_RETRY_FAILED',PQMS_TARGET_TV,video_id=vid,error=repr(exc))
        elif state.get('current') is None and state.get('requested') is None:
         await done(PQMS_TARGET_TV,'failed','pqms_monitor')
  except asyncio.CancelledError:raise
  except Exception as exc:
   log.warning('PQMS monitor: %s',exc)
  await asyncio.sleep(2)

async def play(x):
 try:
  await pqms_play(x)
  debug_event('PQMS_PLAY_REQUESTED','pqms',video_id=x['video_id'])
 except Exception as exc:
  debug_event('PQMS_PLAY_FAILED','pqms',error=repr(exc))
  raise
def base(c,p,tv):
    if not p['playlist_enabled'] or not p['playlist_id']:return None
    available=shuffle_available(c,p,tv,set())
    return available[0] if available else None

async def nxt(tv):
 if party_transitioning:return False
 p=party();tv=tvok(tv,p);debug_event('NEXT_ENTER',tv,party_id=p['id']);l=locks.setdefault(tv,asyncio.Lock())
 async with l:
  with conn() as c:
   if c.execute("SELECT 1 FROM queue WHERE party_id=? AND target_tv=? AND status='playing'",(p['id'],tv)).fetchone():debug_event('NEXT_BLOCKED_PLAYING',tv,party_id=p['id']);return False
   selected=select_queue_candidates(c,p,tv,1)
   if pqms_enabled(tv):
    candidates=select_queue_candidates(c,p,tv,200)
    states=pqms_snapshot.get('items',{})
    chosen=choose_ready_candidate(candidates,states,tv,full_only=False)
    selected=[chosen] if chosen else []
    if not selected:
     debug_event('PQMS_WAIT_FOR_READY',tv,candidates=len(candidates))
     return False
   if selected:x=selected[0];c.execute("UPDATE queue SET status='playing',started_at=CURRENT_TIMESTAMP WHERE id=?",(x['id'],));debug_event('NEXT_QUEUE_SELECTED',tv,queue_id=x['id'],video_id=x['video_id'],title=x['title'],votes=x.get('votes'),position=x.get('position'),source=x.get('source'))
   else:
    b=base(c,p,tv)
    if not b:debug_event('NEXT_NO_ITEM',tv,party_id=p['id']);return False
    k=c.execute("INSERT INTO queue(video_id,title,channel,thumbnail,duration_seconds,requested_by,target_tv,position,source,status,party_id,playlist_id,started_at) VALUES(?,?,?,?,?,'Grundplaylist',?,0,'base','playing',?,?,CURRENT_TIMESTAMP)",(b['video_id'],b['title'],b['channel'],b['thumbnail'],b['duration_seconds'],tv,p['id'],p['playlist_id']));x={**b,'id':k.lastrowid,'target_tv':tv,'source':'base'};debug_event('NEXT_BASE_SELECTED',tv,queue_id=x['id'],video_id=x['video_id'],title=x['title'],duration=x.get('duration_seconds'))
  try:await play(x)
  except Exception:
   # A rejected /api/play must not leave a phantom 'playing' row.
   with conn() as c:c.execute("UPDATE queue SET status='queued',started_at=NULL WHERE id=? AND status='playing'",(x['id'],))
   await cast()
   return False
  await cast();return True
async def done(tv,st='played',reason='unspecified'):
 global next_commit
 if pqms_enabled(tv) and reason!='pqms_monitor' and reason!='host_button_pqms':
  debug_event('PQMS_IGNORED_EXTERNAL_DONE',tv,reason=reason);return
 p=party();tv=tvok(tv,p)
 with conn() as c:
  current=c.execute("SELECT id,video_id,title,duration_seconds,started_at FROM queue WHERE party_id=? AND target_tv=? AND status='playing'",(p['id'],tv)).fetchone()
  n=c.execute("UPDATE queue SET status=?,finished_at=CURRENT_TIMESTAMP WHERE party_id=? AND target_tv=? AND status='playing'",(st,p['id'],tv)).rowcount
  if n and st=='played' and current:shuffle_mark_played(c,p,tv,current['video_id'])
 debug_event('DONE',tv,reason=reason,result_status=st,updated=n,queue_id=current['id'] if current else None,video_id=current['video_id'] if current else None,title=current['title'] if current else None,duration=current['duration_seconds'] if current else None)
 if n:
  arm_start_guard(tv,'done_'+reason)
  committed=next_commit if next_commit and current and next_commit['current']==current['video_id'] and next_commit['party_id']==p['id'] else None
  if not committed or st!='played':next_commit=None
  if committed and st=='played' and (pqms_snapshot.get('current')==committed['next'] or pqms_snapshot.get('selected')==committed['next'] or pqms_snapshot.get('items',{}).get(committed['next'],{}).get('state')=='READY_FULL'):
   # MediaServer has already been authorized to switch; do not issue /api/play again.
   with conn() as c:
    updated=c.execute("UPDATE queue SET status='playing',started_at=CURRENT_TIMESTAMP WHERE id=? AND party_id=? AND status='queued'",(committed['queue_id'],p['id'])).rowcount
   if updated:
    debug_event('PQMS_NEXT_ACTIVATED',tv,video_id=committed['next'])
    await cast();return
  if committed and st=='played':
   await cast();return
  await cast();await nxt(tv)
async def metadata(v=None,u=None):
 v=v or video_id(u or'');a=await details([v]) if v else[]
 if not a:raise HTTPException(400,'Video nicht verfügbar')
 return a[0]
@asynccontextmanager
async def life(app):
 init_db();apply_runtime_settings(settings)
 pqms_task=asyncio.create_task(pqms_monitor())
 prefetch_task=asyncio.create_task(prefetch_loop())
 try:yield
 finally:
  pqms_task.cancel();prefetch_task.cancel()
  await asyncio.gather(pqms_task,prefetch_task,return_exceptions=True)
async def prefetch_loop():
 while True:
  try:await prefetch_party_queue()
  except asyncio.CancelledError:raise
  except Exception as exc:log.warning('Prefetch: %s',exc)
  await asyncio.sleep(max(1,settings.queue_prefetch_interval))
app=FastAPI(version='5.1.1-dev.3',lifespan=life);B=Path(__file__).parent;BANNERS = Path(settings.data_dir) / 'banners'
BANNERS.mkdir(parents=True,exist_ok=True);app.mount("/banners",StaticFiles(directory=BANNERS),name="banners");app.mount('/static',StaticFiles(directory=B/'static'),name='static')
@app.get('/')
async def g():return FileResponse(B/'static/guest.html')
@app.get('/host')
async def h():return FileResponse(B/'static/host.html')
@app.get('/favicon.ico')
async def favicon():return FileResponse(B/'static/favicon.svg',media_type='image/svg+xml')
@app.get('/api/health')
async def health():return {'ok':True,'version':'5.1.1-dev.3'}




@app.get('/api/state')
async def st():return await state()
@app.get('/api/party/public')
async def pp():
 p=party()
 if not p:raise HTTPException(404,'Derzeit läuft keine Party')
 return pub(p)
@app.get('/api/search')
async def sr(q:str):return await search(q)
@app.post('/api/queue')
async def add(b:Add):
 b.requested_by=b.requested_by.strip()
 if not b.requested_by or b.requested_by.lower()=='gast':raise HTTPException(400,'Bitte zuerst einen Namen angeben')
 p=party()
 if p['queue_locked']:raise HTTPException(423,'Musikwünsche sind gesperrt')
 tv=tvok(b.target_tv,p);d=await metadata(b.video_id,b.url)
 with conn() as c:
  existing=c.execute("SELECT id,source,status FROM queue WHERE party_id=? AND target_tv=? AND video_id=? AND status IN ('queued','playing')",(p['id'],tv,d['video_id'])).fetchone()
  if existing and not (existing['source']=='base' and existing['status']=='queued'):raise HTTPException(409,'Titel bereits eingeplant')
  if p['repeat_window'] and c.execute("SELECT 1 FROM (SELECT video_id FROM queue WHERE party_id=? AND target_tv=? AND status IN ('played','skipped') ORDER BY finished_at DESC LIMIT ?) WHERE video_id=?",(p['id'],tv,p['repeat_window'],d['video_id'])).fetchone():raise HTTPException(409,'Titel lief vor Kurzem bereits')
  if p['request_limit'] and c.execute("SELECT COUNT(*) n FROM queue WHERE party_id=? AND guest_id=? AND status='queued'",(p['id'],b.guest_id)).fetchone()['n']>=p['request_limit']:raise HTTPException(429,f'Maximal {p["request_limit"]} offene Wünsche')
  pos=c.execute("SELECT COALESCE(MAX(position),0)+1 n FROM queue WHERE party_id=? AND target_tv=? AND status='queued'",(p['id'],tv)).fetchone()['n']
  if existing:
   c.execute("UPDATE queue SET source='request',requested_by=?,guest_id=?,title=?,channel=?,thumbnail=?,duration_seconds=?,position=? WHERE id=?",(b.requested_by,b.guest_id,d['title'],d['channel'],d['thumbnail'],d['duration_seconds'],pos,existing['id']))
   qid=existing['id']
   debug_event('BASE_PROMOTED_TO_REQUEST',tv,queue_id=qid,video_id=d['video_id'])
  else:
   r=c.execute('INSERT INTO queue(video_id,title,channel,thumbnail,duration_seconds,requested_by,guest_id,target_tv,position,party_id) VALUES(?,?,?,?,?,?,?,?,?,?)',(d['video_id'],d['title'],d['channel'],d['thumbnail'],d['duration_seconds'],b.requested_by,b.guest_id,tv,pos,p['id']))
   qid=r.lastrowid
 await cast();await nxt(tv);asyncio.create_task(prefetch_party_queue());return {'id':qid,'position':pos}
@app.post('/api/queue/{qid}/vote')
async def vote(qid:int,b:Vote):
 with conn() as c:
  old=c.execute('SELECT 1 FROM votes WHERE queue_id=? AND guest_id=?',(qid,b.guest_id)).fetchone();c.execute('DELETE FROM votes WHERE queue_id=? AND guest_id=?',(qid,b.guest_id)) if old else c.execute('INSERT INTO votes VALUES(?,?,CURRENT_TIMESTAMP)',(qid,b.guest_id));c.execute('UPDATE queue SET votes=votes+? WHERE id=?',(-1 if old else 1,qid))
 await cast();asyncio.create_task(prefetch_party_queue());return {'voted':not bool(old)}
@app.post('/api/queue/{qid}/hype')
async def hype(qid:int,b:Vote):
 if not b.guest_id.strip():raise HTTPException(400,'Gast-ID fehlt')
 with conn() as c:
  row=c.execute("SELECT id,status FROM queue WHERE id=?",(qid,)).fetchone()
  if not row or row['status']!='playing':raise HTTPException(409,'Titel läuft nicht mehr')
  old=c.execute('SELECT 1 FROM hype_votes WHERE queue_id=? AND guest_id=?',(qid,b.guest_id)).fetchone()
  c.execute('DELETE FROM hype_votes WHERE queue_id=? AND guest_id=?',(qid,b.guest_id)) if old else c.execute('INSERT INTO hype_votes VALUES(?,?,CURRENT_TIMESTAMP)',(qid,b.guest_id))
  total=c.execute('SELECT COUNT(*) n FROM hype_votes WHERE queue_id=?',(qid,)).fetchone()['n']
 await cast();return {'hyped':not bool(old),'hype_total':total}

@app.post('/api/admin/login')
async def login(b:Auth):au(b.password);return {'ok':True}




@app.post('/api/admin/party/banner')
async def party_banner_upload(banner:UploadFile=File(...),x_admin_password:str=Header(default='')):
 au(x_admin_password);p=party()
 if not p:raise HTTPException(409,'Es läuft keine Party')
 ext={'.jpg':'.jpg','.jpeg':'.jpg','.png':'.png','.webp':'.webp'}.get(Path(banner.filename or '').suffix.lower())
 if not ext or banner.content_type not in {'image/jpeg','image/png','image/webp'}:raise HTTPException(400,'Erlaubt sind JPG, PNG und WebP')
 data=await banner.read(5*1024*1024+1)
 if len(data)>5*1024*1024:raise HTTPException(413,'Banner darf maximal 5 MB groß sein')
 if not data:raise HTTPException(400,'Bannerdatei ist leer')
 name=f'party_{p["id"]}{ext}';target=BANNERS/name
 for candidate in BANNERS.glob(f'party_{p["id"]}.*'):
  if candidate!=target:candidate.unlink(missing_ok=True)
 target.write_bytes(data)
 with conn() as c:c.execute('UPDATE parties SET banner_path=? WHERE id=?',(f'/banners/{name}',p['id']))
 await cast();return {'ok':True,'banner_path':f'/banners/{name}'}
@app.delete('/api/admin/party/banner')
async def party_banner_delete(x_admin_password:str=Header(default='')):
 au(x_admin_password);p=party()
 if not p:raise HTTPException(409,'Es läuft keine Party')
 for candidate in BANNERS.glob(f'party_{p["id"]}.*'):candidate.unlink(missing_ok=True)
 with conn() as c:c.execute("UPDATE parties SET banner_path='' WHERE id=?",(p['id'],))
 await cast();return {'ok':True}
class MediaServerConfig(BaseModel):
 url:str
 token:Optional[str]=None

@app.get('/api/admin/mediaserver')
async def media_config(x_admin_password:str=Header(default='')):
 au(x_admin_password);cfg=pqms_config()
 return {'url':cfg['url'],'token_set':bool(cfg['token']),'stream_url':cfg['url'].rstrip('/')+'/live.m3u8' if cfg['url'] else ''}

@app.get('/api/admin/mediaserver/status')
async def media_status(x_admin_password:str=Header(default='')):
 au(x_admin_password)
 if not pqms_enabled('pqms'):raise HTTPException(503,'MediaServer nicht konfiguriert')
 try:return await pqms_status()
 except Exception as exc:raise HTTPException(502,'MediaServer nicht erreichbar: '+str(exc))
@app.get('/api/admin/mediaserver/cookies/status')
async def media_cookies_status(x_admin_password:str=Header(default='')):
 au(x_admin_password)
 return await _media_cookie_proxy('GET','/api/cookies/status')

@app.post('/api/admin/mediaserver/cookies/check')
async def media_cookies_check(x_admin_password:str=Header(default='')):
 au(x_admin_password)
 return await _media_cookie_proxy('POST','/api/cookies/check')

@app.post('/api/admin/mediaserver/cookies/upload')
async def media_cookies_upload(request:Request,x_admin_password:str=Header(default='')):
 au(x_admin_password)
 length=request.headers.get('content-length','')
 if not length.isdigit() or not 0<int(length)<=1024*1024:raise HTTPException(413,'Cookie-Datei zu groß oder leer')
 data=await request.body()
 if not data or len(data)>1024*1024:raise HTTPException(413,'Cookie-Datei zu groß oder leer')
 return await _media_cookie_proxy('POST','/api/cookies/upload',data)

async def _media_cookie_proxy(method,path,data=None):
 if not pqms_enabled('pqms'):raise HTTPException(503,'MediaServer nicht konfiguriert')
 try:
  async with httpx.AsyncClient(timeout=100) as client:
   response=await client.request(method,pqms_url()+path,headers={'X-API-Key':pqms_token(),**({'Content-Type':'text/plain'} if data is not None else {})},content=data)
  if response.status_code>=400:raise HTTPException(response.status_code,response.json().get('error','MediaServer-Fehler'))
  return response.json()
 except HTTPException:raise
 except Exception:raise HTTPException(502,'MediaServer nicht erreichbar')

@app.put('/api/admin/mediaserver')
async def media_config_update(b:MediaServerConfig,x_admin_password:str=Header(default='')):
 au(x_admin_password)
 from urllib.parse import urlsplit
 url=b.url.strip().rstrip('/');parsed=urlsplit(url)
 if parsed.scheme!='http' or not parsed.hostname or parsed.username or parsed.password or parsed.path or parsed.query or parsed.fragment:
  raise HTTPException(400,'LAN MediaServer URL must be http://host:port')
 with conn() as c:
  c.execute("INSERT INTO settings_store(key,value) VALUES('pqms_url',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(url,))
  if b.token:c.execute("INSERT INTO settings_store(key,value) VALUES('pqms_token',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(b.token,))
 await cast()
 return await media_config(x_admin_password)

THEME_NAMES=('classic','wasteland','inferno','neongrid','neoncoast')
THEME_ICONS=('logo','search','wishes','vote','hype','join','playing','search_section')
THEME_ROOT=Path(settings.data_dir)/'themes'
def theme_config():
 with conn() as c:
  values={r['key']:r['value'] for r in c.execute("SELECT key,value FROM settings_store WHERE key LIKE 'theme_%'")}
 name=values.get('theme_active','wasteland')
 if name not in THEME_NAMES:name='wasteland'
 result={'active':name,'scanlines':values.get('theme_scanlines_'+name,values.get('theme_scanlines','1'))=='1','crt':values.get('theme_crt_'+name,values.get('theme_crt','1'))=='1','scanline_opacity':max(0,min(0.35,float(values.get('theme_scanline_opacity_'+name,values.get('theme_scanline_opacity','0.12'))))),'transliterate':{t:{'display':values.get('theme_transliterate_display_'+t,values.get('theme_transliterate_'+t,'0'))=='1','ui':values.get('theme_transliterate_ui_'+t,'0')=='1'} for t in THEME_NAMES}}
 result['profiles']={t:{'scanlines':values.get('theme_scanlines_'+t,values.get('theme_scanlines','1'))=='1','crt':values.get('theme_crt_'+t,values.get('theme_crt','1'))=='1','scanline_opacity':float(values.get('theme_scanline_opacity_'+t,values.get('theme_scanline_opacity','0.12')))} for t in THEME_NAMES}
 result['backgrounds']={t:f'/api/theme/asset/{t}/background?v={values.get("theme_asset_revision", "0")}' for t in THEME_NAMES if (THEME_ROOT/t/'background').is_file()}
 result['icons']={t:{k:f'/api/theme/icon/{t}/{k}?v={values.get("theme_asset_revision","0")}' for k in THEME_ICONS if (THEME_ROOT/t/'icons'/k).is_file()} for t in THEME_NAMES}
 result['fonts']={t:{k:f'/api/theme/asset/{t}/{k}?v={values.get("theme_asset_revision", "0")}' for k in ('font_display','font_ui') if (THEME_ROOT/t/k).is_file()} for t in THEME_NAMES}
 return result

class ThemePatch(BaseModel):
 active:str
 scanlines:bool=True
 crt:bool=True
 scanline_opacity:float=0.12
 transliterate:dict[str,dict[str,bool]]={}

@app.get('/api/theme')
async def theme_public():return theme_config()

@app.get('/api/theme/asset/{name}/{kind}')
async def theme_asset(name:str,kind:str):
 if name not in THEME_NAMES or kind not in ('background','font_display','font_ui'):raise HTTPException(404)
 path=THEME_ROOT/name/kind
 if not path.is_file():raise HTTPException(404)
 from fastapi.responses import Response
 media=(THEME_ROOT/name/(kind+'.mime')).read_text().strip() if (THEME_ROOT/name/(kind+'.mime')).is_file() else 'application/octet-stream'
 return FileResponse(path,media_type=media,headers={'Cache-Control':'private, max-age=3600','X-Content-Type-Options':'nosniff'})

@app.get('/api/theme/icon/{name}/{kind}')
async def theme_icon(name:str,kind:str):
 if name not in THEME_NAMES or kind not in THEME_ICONS:raise HTTPException(404)
 path=THEME_ROOT/name/'icons'/kind
 if not path.is_file():raise HTTPException(404)
 mime=path.with_name(kind+'.mime').read_text().strip() if path.with_name(kind+'.mime').is_file() else 'image/png'
 return FileResponse(path,media_type=mime,headers={'X-Content-Type-Options':'nosniff','Cache-Control':'private,max-age=3600'})

@app.put('/api/admin/theme/icon/{name}/{kind}')
async def theme_icon_upload(name:str,kind:str,request:Request,x_admin_password:str=Header(default='')):
 au(x_admin_password)
 if name not in THEME_NAMES or kind not in THEME_ICONS:raise HTTPException(404)
 length=request.headers.get('content-length','')
 if not length.isdigit() or not 0<int(length)<=1024*1024:raise HTTPException(413,'Icon maximal 1 MiB')
 data=await request.body();mime=request.headers.get('content-type','').split(';')[0].lower()
 if len(data)!=int(length):raise HTTPException(400,'Unvollständiger Upload')
 valid=(mime=='image/png' and data.startswith(b'\x89PNG\r\n\x1a\n')) or (mime=='image/webp' and data[:4]==b'RIFF' and data[8:12]==b'WEBP')
 if not valid:raise HTTPException(415,'Nur PNG/WebP erlaubt')
 folder=THEME_ROOT/name/'icons';folder.mkdir(parents=True,exist_ok=True)
 import tempfile
 with tempfile.NamedTemporaryFile(dir=folder,delete=False) as tmp:tmp.write(data);temporary=Path(tmp.name)
 temporary.replace(folder/kind);(folder/(kind+'.mime')).write_text(mime)
 with conn() as c:c.execute("INSERT INTO settings_store(key,value) VALUES('theme_asset_revision',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(str(time.time_ns()),))
 await cast();return theme_config()

@app.delete('/api/admin/theme/icon/{name}/{kind}')
async def theme_icon_delete(name:str,kind:str,x_admin_password:str=Header(default='')):
 au(x_admin_password)
 if name not in THEME_NAMES or kind not in THEME_ICONS:raise HTTPException(404)
 for f in (THEME_ROOT/name/'icons'/kind,THEME_ROOT/name/'icons'/(kind+'.mime')):f.unlink(missing_ok=True)
 with conn() as c:c.execute("INSERT INTO settings_store(key,value) VALUES('theme_asset_revision',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(str(time.time_ns()),))
 await cast();return theme_config()

@app.put('/api/admin/theme')
async def theme_update(b:ThemePatch,x_admin_password:str=Header(default='')):
 au(x_admin_password)
 if b.active not in THEME_NAMES or not 0<=b.scanline_opacity<=0.35:raise HTTPException(400,'Ungültige Design-Einstellung')
 values={'theme_active':b.active,'theme_scanlines_'+b.active:'1' if b.scanlines else '0','theme_crt_'+b.active:'1' if b.crt else '0','theme_scanline_opacity_'+b.active:str(b.scanline_opacity)}
 for name,roles in b.transliterate.items():
  if name in THEME_NAMES:
   for role in ('display','ui'):
    if role in roles:values['theme_transliterate_'+role+'_'+name]='1' if roles[role] else '0'
 with conn() as c:
  for k,v in values.items():c.execute('INSERT INTO settings_store(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',(k,v))
 await cast();return theme_config()

@app.put('/api/admin/theme/asset/{name}/{kind}')
async def theme_upload(name:str,kind:str,request:Request,x_admin_password:str=Header(default='')):
 au(x_admin_password)
 if name not in THEME_NAMES or kind not in ('background','font_display','font_ui'):raise HTTPException(404)
 length=request.headers.get('content-length','')
 if not length.isdigit() or not 0<int(length)<=4*1024*1024:raise HTTPException(413,'Datei maximal 4 MiB')
 data=await request.body()
 if len(data)!=int(length):raise HTTPException(400,'Unvollständiger Upload')
 mime=request.headers.get('content-type','').split(';')[0].lower()
 if kind=='background':
  valid=(mime=='image/png' and data.startswith(b'\x89PNG\r\n\x1a\n')) or (mime=='image/jpeg' and data.startswith(b'\xff\xd8\xff')) or (mime=='image/webp' and data[:4]==b'RIFF' and data[8:12]==b'WEBP')
 else:
  valid=(mime=='font/woff2' and data.startswith(b'wOF2')) or (mime in ('font/ttf','application/x-font-ttf') and data.startswith(b'\x00\x01\x00\x00')) or (mime=='font/otf' and data.startswith(b'OTTO'))
 if not valid:raise HTTPException(415,'Nur PNG/JPEG/WebP bzw. WOFF2/TTF/OTF erlaubt')
 folder=THEME_ROOT/name;folder.mkdir(parents=True,exist_ok=True)
 import tempfile
 with tempfile.NamedTemporaryFile(dir=folder,delete=False) as tmp:
  tmp.write(data);temporary=Path(tmp.name)
 temporary.replace(folder/kind)
 (folder/(kind+'.mime')).write_text(mime)
 with conn() as c:c.execute("INSERT INTO settings_store(key,value) VALUES('theme_asset_revision',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(str(time.time_ns()),))
 await cast();return theme_config()

@app.delete('/api/admin/theme/asset/{name}/{kind}')
async def theme_delete(name:str,kind:str,x_admin_password:str=Header(default='')):
 au(x_admin_password)
 if name not in THEME_NAMES or kind not in ('background','font_display','font_ui'):raise HTTPException(404)
 for file in (THEME_ROOT/name/kind,THEME_ROOT/name/(kind+'.mime')):file.unlink(missing_ok=True)
 with conn() as c:c.execute("INSERT INTO settings_store(key,value) VALUES('theme_asset_revision',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(str(time.time_ns()),))
 await cast();return theme_config()

@app.get('/api/admin/settings')
async def admin_settings(x_admin_password:str=Header(default='')):au(x_admin_password);return all_settings()
@app.patch('/api/admin/settings')
async def admin_settings_patch(b:RuntimeSettingsPatch,x_admin_password:str=Header(default='')):
 au(x_admin_password)
 try:r=set_settings(b.values);apply_runtime_settings(settings)
 except (ValueError,TypeError) as e:raise HTTPException(400,str(e))
 await cast();return r
@app.post('/api/admin/start')
async def start(b:Tv,x_admin_password:str=Header(default='')):au(x_admin_password);return {'started':await nxt(b.target_tv)}
@app.post('/api/admin/skip')
async def skip(b:Tv,x_admin_password:str=Header(default='')):
 global next_commit
 au(x_admin_password);p=party()
 if not p:raise HTTPException(409,'Es läuft keine Party')
 lead=tvok(b.target_tv,p)
 debug_event('MANUAL_SKIP_BUTTON',lead,backend='mediaserver')
 if pqms_enabled(lead):
  next_commit=None
  with conn() as c:
   row=c.execute("SELECT video_id FROM queue WHERE party_id=? AND target_tv=? AND status='playing'",(p['id'],lead)).fetchone()
  if not row:return {'ok':False,'reason':'nothing_playing'}
  try:await pqms_request('/api/skip',{'id':row['video_id']})
  except httpx.HTTPStatusError as exc:
   # If the MediaServer has already lost this playback, a host skip must still work.
   try:status=await pqms_status()
   except Exception:raise HTTPException(502,'MediaServer skip failed: '+str(exc))
   if status.get('current') is not None or status.get('requested') is not None:
    raise HTTPException(502,'MediaServer skip failed: '+str(exc))
   debug_event('PQMS_SKIP_IDLE_RECOVERY',lead,video_id=row['video_id'])
   await done(lead,'skipped','host_button_pqms')
   return {'ok':True,'method':'pqms_idle_recovery','lead':lead}
  except Exception as exc:raise HTTPException(502,'MediaServer skip failed: '+str(exc))
  # Wait until the stream loop acknowledges skip before dispatching next.
  import httpx
  for _ in range(40):
   async with httpx.AsyncClient(timeout=3.0) as client:
    state=(await client.get(pqms_url()+'/api/status')).json()
   if state.get('current')!=row['video_id']:break
   await asyncio.sleep(.1)
  else:raise HTTPException(504,'MediaServer did not acknowledge skip')
  await done(lead,'skipped','host_button_pqms')
  return {'ok':True,'method':'pqms_authoritative','lead':lead}


@app.post('/api/admin/queue/reorder')
async def queue_reorder(b:QueueReorder,x_admin_password:str=Header(default='')):
 au(x_admin_password);p=party();tv=tvok(b.target_tv,p)
 with conn() as c:
  valid={r['id'] for r in c.execute("SELECT id FROM queue WHERE party_id=? AND target_tv=? AND status='queued'",(p['id'],tv))}
  if set(b.ids)!=valid:raise HTTPException(409,'Queue hat sich geändert. Bitte Ansicht neu laden.')
  total=len(b.ids)
  for index,qid in enumerate(b.ids):c.execute("UPDATE queue SET admin_priority=? WHERE id=?",(total-index,qid))
 await cast();asyncio.create_task(prefetch_party_queue());return {'ok':True}
@app.post('/api/admin/queue/{qid}/next')
async def queue_next(qid:int,x_admin_password:str=Header(default='')):
 au(x_admin_password);p=party()
 with conn() as c:
  row=c.execute("SELECT target_tv FROM queue WHERE id=? AND party_id=? AND status='queued'",(qid,p['id'])).fetchone()
  if not row:raise HTTPException(404,'Queue-Eintrag nicht gefunden')
  top=c.execute("SELECT COALESCE(MAX(admin_priority),0)+1 n FROM queue WHERE party_id=? AND target_tv=? AND status='queued'",(p['id'],row['target_tv'])).fetchone()['n']
  c.execute('UPDATE queue SET admin_priority=? WHERE id=?',(top,qid))
 await cast();asyncio.create_task(prefetch_party_queue());return {'ok':True}
@app.delete('/api/admin/queue/{qid}')
async def queue_delete(qid:int,x_admin_password:str=Header(default='')):
 if next_commit and next_commit['queue_id']==qid:raise HTTPException(409,'Titel bereits als Nächstes festgelegt')
 au(x_admin_password);p=party()
 with conn() as c:
  n=c.execute("DELETE FROM queue WHERE id=? AND party_id=? AND status='queued'",(qid,p['id'])).rowcount
 if not n:raise HTTPException(404,'Queue-Eintrag nicht gefunden oder bereits gestartet')
 await cast();return {'ok':True}
@app.patch('/api/admin/party')
async def patch(b:PartyPatch,x_admin_password:str=Header(default='')):
 au(x_admin_password);p=party();d=b.model_dump(exclude_none=True)
 d.pop('allowed_devices',None);d.pop('default_tv',None);d.pop('sync_mode',None)
 
 with conn() as c:
  for k,v in d.items():c.execute(f'UPDATE parties SET {k}=? WHERE id=?',(int(v) if isinstance(v,bool) else v,p['id']))
 await cast();return {'ok':True}

def close_party(c,p):
 if not p:return
 c.execute("UPDATE queue SET status='played',finished_at=COALESCE(finished_at,CURRENT_TIMESTAMP) WHERE party_id=? AND status='playing'",(p['id'],))
 c.execute("UPDATE queue SET status='cancelled',finished_at=COALESCE(finished_at,CURRENT_TIMESTAMP) WHERE party_id=? AND status='queued'",(p['id'],))
 c.execute("UPDATE parties SET active=0,queue_locked=1,ended_at=COALESCE(ended_at,CURRENT_TIMESTAMP) WHERE id=?",(p['id'],))

@app.get('/api/admin/parties')
async def party_archive(x_admin_password:str=Header(default='')):
 au(x_admin_password)
 with conn() as c:return [dict(r) for r in c.execute("""
 SELECT p.id,p.name,p.active,p.started_at,p.ended_at,
  COUNT(CASE WHEN q.status IN ('played','skipped') THEN 1 END) played_total,
  COALESCE(SUM(CASE WHEN q.source='request' AND q.status IN ('played','skipped') THEN 1 ELSE 0 END),0) request_total,
  COALESCE(SUM(CASE WHEN q.status IN ('played','skipped') THEN q.votes ELSE 0 END),0) votes_total,
  (SELECT requested_by FROM queue qr WHERE qr.party_id=p.id AND qr.source='request' AND qr.status IN ('played','skipped') GROUP BY requested_by ORDER BY COUNT(*) DESC,requested_by LIMIT 1) top_requester,
  (SELECT COUNT(*) FROM queue qr WHERE qr.party_id=p.id AND qr.source='request' AND qr.status IN ('played','skipped') AND qr.requested_by=(SELECT requested_by FROM queue qrr WHERE qrr.party_id=p.id AND qrr.source='request' AND qrr.status IN ('played','skipped') GROUP BY requested_by ORDER BY COUNT(*) DESC,requested_by LIMIT 1)) top_requester_count,
  (SELECT channel FROM queue qa WHERE qa.party_id=p.id AND qa.status IN ('played','skipped') AND COALESCE(qa.channel,'')<>'' GROUP BY channel ORDER BY COUNT(*) DESC,channel LIMIT 1) top_artist,
  (SELECT COUNT(*) FROM queue qa WHERE qa.party_id=p.id AND qa.status IN ('played','skipped') AND qa.channel=(SELECT channel FROM queue qaa WHERE qaa.party_id=p.id AND qaa.status IN ('played','skipped') AND COALESCE(qaa.channel,'')<>'' GROUP BY channel ORDER BY COUNT(*) DESC,channel LIMIT 1)) top_artist_count,
  (SELECT title FROM queue qv WHERE qv.party_id=p.id AND qv.status IN ('played','skipped') ORDER BY votes DESC,title LIMIT 1) top_voted_title,
  COALESCE((SELECT votes FROM queue qv WHERE qv.party_id=p.id AND qv.status IN ('played','skipped') ORDER BY votes DESC,title LIMIT 1),0) top_voted_votes,
  (SELECT title FROM queue qh WHERE qh.party_id=p.id AND qh.status IN ('played','skipped') ORDER BY (SELECT COUNT(*) FROM hype_votes hv WHERE hv.queue_id=qh.id) DESC,title LIMIT 1) top_hype_title,
  COALESCE((SELECT COUNT(*) FROM hype_votes hv WHERE hv.queue_id=(SELECT id FROM queue qh WHERE qh.party_id=p.id AND qh.status IN ('played','skipped') ORDER BY (SELECT COUNT(*) FROM hype_votes hv2 WHERE hv2.queue_id=qh.id) DESC,title LIMIT 1)),0) top_hype_votes
 FROM parties p LEFT JOIN queue q ON q.party_id=p.id
 GROUP BY p.id ORDER BY p.started_at DESC,p.id DESC
 """)]

@app.delete('/api/admin/parties/{pid}')
async def party_delete(pid:int,x_admin_password:str=Header(default='')):
 au(x_admin_password)
 with conn() as c:
  p=c.execute('SELECT id,name,active FROM parties WHERE id=?',(pid,)).fetchone()
  if not p:raise HTTPException(404,'Party nicht gefunden')
  if p['active']:raise HTTPException(409,'Die aktive Party kann nicht gelöscht werden')
  qids=[r['id'] for r in c.execute('SELECT id FROM queue WHERE party_id=?',(pid,))]
  if qids:
   ph=','.join('?' for _ in qids);c.execute(f'DELETE FROM votes WHERE queue_id IN ({ph})',qids);c.execute(f'DELETE FROM hype_votes WHERE queue_id IN ({ph})',qids)
  c.execute('DELETE FROM base_play_history WHERE party_id=?',(pid,))
  c.execute('DELETE FROM queue WHERE party_id=?',(pid,))
  c.execute('DELETE FROM parties WHERE id=?',(pid,))
 return {'ok':True,'id':pid,'name':p['name']}

@app.post('/api/admin/party/close')
async def party_close(x_admin_password:str=Header(default='')):
 global party_transitioning
 async with party_transition_lock:
  party_transitioning=True
  try:
    au(x_admin_password);p=party()
    if not p:raise HTTPException(409,'Es läuft keine Party')
    await pqms_flush()
    with conn() as c:close_party(c,p)
    pb.clear();guard.clear();rest_unavailable_since.clear();sync_recovery.clear();queue_recovery_after.clear();natural_end_pending.clear()
    for item in play_pending.values():
     if item.get('task') and not item['task'].done():item['task'].cancel()
    play_pending.clear()
    for task in idle.values():
     if not task.done():task.cancel()
    idle.clear();await cast();return {'ok':True,'party_id':p['id']}
  finally:
   party_transitioning=False

@app.post('/api/admin/parties')
async def party_create(b:PartyCreate,x_admin_password:str=Header(default='')):
 global party_transitioning
 async with party_transition_lock:
  party_transitioning=True
  try:
    au(x_admin_password);name=b.name.strip()
    if not name:raise HTTPException(400,'Partyname fehlt')
    current=party()
    available_devices=devices()
    selected_default_tv=default_tv()
    if b.clone_current and not current:raise HTTPException(409,'Keine aktive Party zum Klonen vorhanden')
    if not b.clone_current:
     if b.playlist_id is None:raise HTTPException(400,'Bitte vor dem Start eine Grundplaylist waehlen')
     with conn() as c:
      if not c.execute('SELECT 1 FROM playlists WHERE id=?',(b.playlist_id,)).fetchone():
       raise HTTPException(404,'Grundplaylist nicht gefunden')
    await pqms_flush()
    with conn() as c:
     if current:close_party(c,current)
     if b.clone_current:
      values={k:current[k] for k in ('playlist_id','allowed_devices','default_tv','request_limit','repeat_window','upvote_sort','playlist_enabled','sync_mode')};values['detect_external_skip']=1
     else:
      available=available_devices
      if not available:raise HTTPException(409,'MediaServer zuerst konfigurieren')
      allowed=b.allowed_devices or [x['id'] for x in available]
      selected_default=b.default_tv if b.default_tv in allowed else (selected_default_tv if selected_default_tv in allowed else allowed[0])
      values={'playlist_id':b.playlist_id,'allowed_devices':'pqms','default_tv':'pqms','request_limit':settings.max_requests_per_guest if b.request_limit is None else b.request_limit,'repeat_window':settings.base_playlist_recent_exclude if b.repeat_window is None else b.repeat_window,'upvote_sort':1 if b.upvote_sort is None else int(b.upvote_sort),'detect_external_skip':1,'playlist_enabled':1 if b.playlist_enabled is None else int(b.playlist_enabled),'sync_mode':0 if b.sync_mode is None else int(b.sync_mode)}
     values['allowed_devices']='pqms';values['default_tv']='pqms';values['sync_mode']=0
     r=c.execute("INSERT INTO parties(name,playlist_id,allowed_devices,default_tv,request_limit,repeat_window,queue_locked,upvote_sort,detect_external_skip,playlist_enabled,sync_mode,active,started_at,ended_at) VALUES(?,?,?,?,?,?,0,?,?,?,?,?,CURRENT_TIMESTAMP,NULL)",(name,values['playlist_id'],values['allowed_devices'],values['default_tv'],values['request_limit'],values['repeat_window'],values['upvote_sort'],values['detect_external_skip'],values['playlist_enabled'],values['sync_mode'],1))
    pb.clear();guard.clear();rest_unavailable_since.clear();sync_recovery.clear();queue_recovery_after.clear();natural_end_pending.clear()
    for item in play_pending.values():
     if item.get('task') and not item['task'].done():item['task'].cancel()
    play_pending.clear()
    for task in idle.values():
     if not task.done():task.cancel()
    idle.clear();await cast();return {'ok':True,'id':r.lastrowid}
  finally:
   party_transitioning=False





@app.get('/api/admin/playback-debug')
async def playback_debug(limit:int=200,tv:Optional[str]=None,full:bool=False,x_admin_password:str=Header(default='')):
 au(x_admin_password);limit=max(1,min(limit,500));events=list(diag)
 if tv:events=[x for x in events if x.get('tv')==tv]
 if not full:events=[x for x in events if x.get('kind') not in {'PROGRESS','QUEUE_WINDOW_READY','SYNC_FOLLOWER_PROGRESS'}]
 return {'version':'5.1.1-dev.3','generated_at':datetime.now(ZoneInfo(settings.tz)).isoformat(timespec='seconds'),'devices':current_diag(),'events':events[-limit:]}

@app.delete('/api/admin/playback-debug')
async def playback_debug_clear(x_admin_password:str=Header(default='')):
 au(x_admin_password);diag.clear();debug_event('DEBUG_CLEARED');return {'ok':True}
def pname(c,name,exclude=None):
 q='SELECT 1 FROM playlists WHERE lower(name)=lower(?)'+(' AND id<>?' if exclude else'');return c.execute(q,(name,exclude) if exclude else(name,)).fetchone()
@app.post('/api/admin/playlists')
async def plnew(b:PlaylistCreate,x_admin_password:str=Header(default='')):
 au(x_admin_password);n=b.name.strip()
 with conn() as c:
  if not n:raise HTTPException(400,'Playlistname fehlt')
  if pname(c,n):raise HTTPException(409,'Playlistname existiert bereits')
  r=c.execute('INSERT INTO playlists(name) VALUES(?)',(n,))
 await cast();return {'id':r.lastrowid}
@app.get('/api/admin/playlists/{pid}/items')
async def plitems(pid:int,x_admin_password:str=Header(default='')):
 au(x_admin_password)
 with conn() as c:return [dict(r) for r in c.execute('SELECT * FROM playlist_items WHERE playlist_id=? ORDER BY position,id',(pid,))]
@app.patch('/api/admin/playlists/{pid}')
async def plrename(pid:int,b:PlaylistRename,x_admin_password:str=Header(default='')):
 au(x_admin_password);n=b.name.strip()
 with conn() as c:
  if pname(c,n,pid):raise HTTPException(409,'Playlistname existiert bereits')
  c.execute('UPDATE playlists SET name=? WHERE id=?',(n,pid))
 await cast();return {'ok':True}
@app.post('/api/admin/playlists/{pid}/clone')
async def plclone(pid:int,b:PlaylistClone,x_admin_password:str=Header(default='')):
 au(x_admin_password);n=b.name.strip()
 with conn() as c:
  if pname(c,n):raise HTTPException(409,'Playlistname existiert bereits')
  r=c.execute('INSERT INTO playlists(name) VALUES(?)',(n,));nid=r.lastrowid;c.execute("INSERT INTO playlist_items(playlist_id,video_id,title,channel,thumbnail,duration_seconds,enabled,position,added_from) SELECT ?,video_id,title,channel,thumbnail,duration_seconds,enabled,position,'clone' FROM playlist_items WHERE playlist_id=?",(nid,pid))
 await cast();return {'id':nid}
@app.delete('/api/admin/playlists/{pid}')
async def pldel(pid:int,x_admin_password:str=Header(default='')):
 au(x_admin_password)
 with conn() as c:
  if c.execute('SELECT 1 FROM parties WHERE playlist_id=?',(pid,)).fetchone():raise HTTPException(409,'Playlist ist noch einer Party zugeordnet')
  c.execute('DELETE FROM playlists WHERE id=?',(pid,))
 await cast();return {'ok':True}
@app.post('/api/admin/playlists/item')
async def pladd(b:PlaylistAdd,x_admin_password:str=Header(default='')):
 au(x_admin_password)
 if b.history_id:
  with conn() as c:r=c.execute('SELECT * FROM queue WHERE id=?',(b.history_id,)).fetchone()
  d=dict(r);src='history'
 else:d=await metadata(b.video_id,b.url);src='manual'
 with conn() as c:pos=c.execute('SELECT COALESCE(MAX(position),0)+1 n FROM playlist_items WHERE playlist_id=?',(b.playlist_id,)).fetchone()['n'];c.execute('INSERT OR IGNORE INTO playlist_items(playlist_id,video_id,title,channel,thumbnail,duration_seconds,position,added_from) VALUES(?,?,?,?,?,?,?,?)',(b.playlist_id,d['video_id'],d['title'],d['channel'],d['thumbnail'],d['duration_seconds'],pos,src))
 await cast();return {'ok':True}
@app.get('/api/admin/request-history')
async def request_history(party_id:Optional[int]=None,page:int=1,include_handled:bool=False,q:str='',x_admin_password:str=Header(default='')):
 au(x_admin_password)
 if page<1:raise HTTPException(400,'Ungültige Seite')
 where="q.source='request' AND q.status IN ('played','skipped')"
 params=[]
 if party_id is not None:where+=' AND q.party_id=?';params.append(party_id)
 if not include_handled:where+=' AND h.queue_id IS NULL'
 if q.strip():
  where+=" AND (q.title LIKE ? OR q.channel LIKE ? OR q.requested_by LIKE ? OR p.name LIKE ?)"
  params.extend(['%'+q.strip()+'%']*4)
 join='FROM queue q JOIN parties p ON p.id=q.party_id LEFT JOIN request_archive_handled h ON h.queue_id=q.id'
 with conn() as c:
  total=c.execute('SELECT COUNT(*) '+join+' WHERE '+where,params).fetchone()[0]
  rows=[dict(r) for r in c.execute('SELECT q.id,q.party_id,p.name party_name,q.video_id,q.title,q.channel,q.thumbnail,q.duration_seconds,q.requested_by,q.created_at,q.started_at,q.status,h.handled_at '+join+' WHERE '+where+' ORDER BY q.created_at DESC,q.id DESC LIMIT 50 OFFSET ?',params+[(page-1)*50])]
 return {'items':rows,'total':total,'page':page,'pages':max(1,(total+49)//50)}
class RequestArchiveMark(BaseModel):
 queue_ids:list[int]=[]
 party_id:Optional[int]=None
 all_visible:bool=False
@app.post('/api/admin/request-history/mark-handled')
async def request_history_mark(b:RequestArchiveMark,x_admin_password:str=Header(default='')):
 au(x_admin_password)
 with conn() as c:
  if b.all_visible:
   sql="SELECT id FROM queue WHERE source='request' AND status IN ('played','skipped')"
   params=[]
   if b.party_id is not None:sql+=' AND party_id=?';params.append(b.party_id)
   ids=[r['id'] for r in c.execute(sql,params)]
  else:
   ids=list(dict.fromkeys(b.queue_ids))
   if len(ids)>500:raise HTTPException(400,'Maximal 500 Einträge')
  for qid in ids:
   c.execute("INSERT OR IGNORE INTO request_archive_handled(queue_id) SELECT id FROM queue WHERE id=? AND source='request' AND status IN ('played','skipped')",(qid,))
 return {'marked':len(ids)}
class RequestHistoryImport(BaseModel):
 playlist_id:int
 queue_ids:list[int]
@app.post('/api/admin/request-history/import')
async def request_history_import(b:RequestHistoryImport,x_admin_password:str=Header(default='')):
 au(x_admin_password)
 ids=list(dict.fromkeys(b.queue_ids))
 if not ids or len(ids)>500:raise HTTPException(400,'1 bis 500 Wünsche auswählen')
 with conn() as c:
  if not c.execute('SELECT 1 FROM playlists WHERE id=?',(b.playlist_id,)).fetchone():raise HTTPException(404,'Playlist nicht gefunden')
  ph=','.join('?' for _ in ids)
  rows=[dict(r) for r in c.execute(f"SELECT * FROM queue WHERE id IN ({ph}) AND source='request' AND status IN ('played','skipped')",ids)]
  if len(rows)!=len(ids):raise HTTPException(409,'Wunschhistorie hat sich geändert')
  pos=c.execute('SELECT COALESCE(MAX(position),0) n FROM playlist_items WHERE playlist_id=?',(b.playlist_id,)).fetchone()['n']
  added=0
  for r in rows:
   pos+=1
   added+=c.execute("INSERT OR IGNORE INTO playlist_items(playlist_id,video_id,title,channel,thumbnail,duration_seconds,position,added_from) VALUES(?,?,?,?,?,?,?,'request_history')",(b.playlist_id,r['video_id'],r['title'],r['channel'],r['thumbnail'],r['duration_seconds'],pos)).rowcount
   c.execute('INSERT OR IGNORE INTO request_archive_handled(queue_id) VALUES(?)',(r['id'],))
 await cast()
 return {'added':added,'duplicates':len(rows)-added}
@app.post('/api/admin/playlists/import')
async def plimport(b:PlaylistImport,x_admin_password:str=Header(default='')):
 au(x_admin_password);a=await playlist(b.playlist);n=0
 with conn() as c:
  pos=c.execute('SELECT COALESCE(MAX(position),0) n FROM playlist_items WHERE playlist_id=?',(b.playlist_id,)).fetchone()['n']
  for d in a:
   pos+=1;n+=c.execute("INSERT OR IGNORE INTO playlist_items(playlist_id,video_id,title,channel,thumbnail,duration_seconds,position,added_from) VALUES(?,?,?,?,?,?,?,'youtube_playlist')",(b.playlist_id,d['video_id'],d['title'],d['channel'],d['thumbnail'],d['duration_seconds'],pos)).rowcount
 await cast();return {'found':len(a),'added':n}
@app.delete('/api/admin/playlists/item/{iid}')
async def pldelitem(iid:int,x_admin_password:str=Header(default='')):
 au(x_admin_password)
 with conn() as c:c.execute('DELETE FROM playlist_items WHERE id=?',(iid,))
 await cast();return {'ok':True}
@app.post('/api/admin/playlists/reorder')
async def playlist_reorder(b:PlaylistReorder,x_admin_password:str=Header(default='')):
 au(x_admin_password)
 with conn() as c:
  valid={r['id'] for r in c.execute('SELECT id FROM playlist_items WHERE playlist_id=?',(b.playlist_id,))}
  if set(b.ids)!=valid or len(b.ids)!=len(valid):raise HTTPException(409,'Playlist hat sich geändert. Bitte Ansicht neu laden.')
  for position,item_id in enumerate(b.ids,1):c.execute('UPDATE playlist_items SET position=? WHERE id=? AND playlist_id=?',(position,item_id,b.playlist_id))
 await cast();return {'ok':True}
@app.post('/api/admin/playlists/bulk')
async def playlist_bulk(b:PlaylistBulk,x_admin_password:str=Header(default='')):
 au(x_admin_password)
 if b.mode not in ('copy','move'):raise HTTPException(400,'Modus muss copy oder move sein')
 if b.source_playlist_id==b.target_playlist_id:raise HTTPException(400,'Quell- und Zielplaylist müssen unterschiedlich sein')
 if not b.item_ids:raise HTTPException(400,'Keine Titel ausgewählt')
 copied=0;skipped=0
 with conn() as c:
  if not c.execute('SELECT 1 FROM playlists WHERE id=?',(b.target_playlist_id,)).fetchone():raise HTTPException(404,'Zielplaylist nicht gefunden')
  ph=','.join('?' for _ in b.item_ids)
  rows=[dict(r) for r in c.execute(f'SELECT * FROM playlist_items WHERE playlist_id=? AND id IN ({ph})',(b.source_playlist_id,*b.item_ids))]
  if len(rows)!=len(set(b.item_ids)):raise HTTPException(409,'Mindestens ein ausgewählter Titel wurde zwischenzeitlich geändert')
  pos=c.execute('SELECT COALESCE(MAX(position),0) n FROM playlist_items WHERE playlist_id=?',(b.target_playlist_id,)).fetchone()['n']
  for row in sorted(rows,key=lambda x:(x['position'],x['id'])):
   pos+=1
   inserted=c.execute("INSERT OR IGNORE INTO playlist_items(playlist_id,video_id,title,channel,thumbnail,duration_seconds,enabled,position,added_from) VALUES(?,?,?,?,?,?,?,?,?)",(b.target_playlist_id,row['video_id'],row['title'],row['channel'],row['thumbnail'],row['duration_seconds'],row['enabled'],pos,'copy' if b.mode=='copy' else 'move')).rowcount
   copied+=inserted;skipped+=0 if inserted else 1
  if b.mode=='move':c.execute(f'DELETE FROM playlist_items WHERE playlist_id=? AND id IN ({ph})',(b.source_playlist_id,*b.item_ids))
  for playlist_id in {b.source_playlist_id,b.target_playlist_id}:
   ids=[r['id'] for r in c.execute('SELECT id FROM playlist_items WHERE playlist_id=? ORDER BY position,id',(playlist_id,))]
   for position,item_id in enumerate(ids,1):c.execute('UPDATE playlist_items SET position=? WHERE id=?',(position,item_id))
 await cast();return {'ok':True,'copied':copied,'skipped':skipped,'mode':b.mode}
@app.patch('/api/admin/playlists/item/{iid}')
async def playlist_item_patch(iid:int,b:PlaylistItemPatch,x_admin_password:str=Header(default='')):
 au(x_admin_password)
 with conn() as c:
  if not c.execute('UPDATE playlist_items SET enabled=? WHERE id=?',(int(b.enabled),iid)).rowcount:raise HTTPException(404,'Playlist-Titel nicht gefunden')
 await cast();return {'ok':True}
@app.websocket('/ws')
async def ws(w:WebSocket):
 await w.accept();clients.add(w);await w.send_json(await state())
 try:
  while True:await w.receive_text()
 except WebSocketDisconnect:clients.discard(w)

@app.get('/api/admin/stats')
async def stats(x_admin_password:str=Header(default='')):
 au(x_admin_password)
 with conn() as c:return [dict(r) for r in c.execute("SELECT video_id,title,COUNT(*) played_total,SUM(CASE WHEN source='request' THEN 1 ELSE 0 END) requested_total,SUM(CASE WHEN status='skipped' THEN 1 ELSE 0 END) skipped_total,SUM(votes) votes_total FROM queue WHERE status IN ('played','skipped') GROUP BY video_id,title ORDER BY played_total DESC LIMIT 100")]
def local_time(value):
 if not value:return None
 try:
  d=datetime.fromisoformat(str(value).replace(' ','T'))
  if d.tzinfo is None:d=d.replace(tzinfo=timezone.utc)
  return d.astimezone(ZoneInfo(settings.tz))
 except:return None

def duration_text(seconds):
 seconds=max(0,int(seconds or 0));h,rest=divmod(seconds,3600);m=rest//60
 return f'{h} Stunden {m} Minuten' if h else f'{m} Minuten'

def recap_html(p,rows):
 safe=lambda x:html.escape(str(x or''))
 start=next((local_time(r.get('started_at') or r.get('created_at')) for r in rows if local_time(r.get('started_at') or r.get('created_at'))),local_time(p.get('started_at')))
 end=local_time(p.get('ended_at')) or next((local_time(r.get('finished_at')) for r in reversed(rows) if r.get('finished_at')),None) or datetime.now(ZoneInfo(settings.tz))
 seconds=max(0,(end-start).total_seconds()) if start else 0
 played=[r for r in rows if r['status']=='played'];skipped=[r for r in rows if r['status']=='skipped'];requests=[r for r in rows if r['source']=='request'];bases=[r for r in rows if r['source']=='base']
 requesters={};artists={}
 for r in requests:
  n=(r.get('requested_by') or 'Gast').strip() or 'Gast';requesters[n]=requesters.get(n,0)+1
 for r in rows:
  n=(r.get('channel') or 'Unbekannt').strip() or 'Unbekannt';artists[n]=artists.get(n,0)+1
 top_req=max(requesters.items(),key=lambda x:(x[1],x[0])) if requesters else ('–',0);top_artist=max(artists.items(),key=lambda x:(x[1],x[0])) if artists else ('–',0);top_vote=max(rows,key=lambda r:(r.get('votes') or 0,r.get('title') or''),default=None);votes=sum(int(r.get('votes') or 0) for r in rows);hypes=sum(int(r.get('hypes') or 0) for r in rows);top_hype=max(rows,key=lambda r:(r.get('hypes') or 0,r.get('title') or''),default=None)
 date=(start or local_time(p.get('started_at')));date_text=date.strftime('%d.%m.%Y') if date else 'ohne Datum';start_text=start.strftime('%H:%M Uhr') if start else 'unbekannter Uhrzeit'
 cards=[('🎵','Titel gespielt',len(played)),('🎤','Wünsche',len(requests)),('👍','Upvotes',votes),('👥','Wunschgeber',len(requesters)),('⏱️','Partydauer',duration_text(seconds)),('⏭️','Übersprungen',len(skipped)),('🔥','Hypes',hypes)]
 cards_html=''.join(f'<div class="stat"><span>{i}</span><strong>{safe(v)}</strong><small>{safe(n)}</small></div>' for i,n,v in cards)
 records=f'<div class="records"><div><span>🏆 Meiste Wünsche</span><strong>{safe(top_req[0])}</strong><small>{top_req[1]} Wünsche</small></div><div><span>🔥 Meiste Upvotes</span><strong>{safe(top_vote["title"]) if top_vote else "–"}</strong><small>{int(top_vote.get("votes") or 0) if top_vote else 0} Votes</small></div><div><span>🎸 Top-Künstler/Kanal</span><strong>{safe(top_artist[0])}</strong><small>{top_artist[1]} Titel</small></div><div><span>🔥 Hype des Abends</span><strong>{safe(top_hype['title']) if top_hype else '–'}</strong><small>{int(top_hype.get('hypes') or 0) if top_hype else 0} Hypes</small></div><div><span>📻 Musikmix</span><strong>{len(requests)} Wünsche / {len(bases)} Basis</strong><small>{len(rows)} Titel insgesamt</small></div></div>'
 tracks=[]
 for i,r in enumerate(rows,1):
  d=local_time(r.get('started_at') or r.get('created_at'));clock=d.strftime('%H:%M') if d else '–';source='Wunsch' if r['source']=='request' else 'Grundplaylist';status='übersprungen' if r['status']=='skipped' else 'gespielt';who=r.get('requested_by') if r['source']=='request' else 'Grundplaylist'
  tracks.append(f'<article class="track"><div class="number">{i}</div><div class="time">{clock}</div><img src="{safe(r.get("thumbnail"))}" alt=""><div><h3>{safe(r["title"])}</h3><p>{safe(r.get("channel"))}</p><div class="meta"><span>👤 {safe(who)}</span><span>👍 {int(r.get("votes") or 0)}</span><span>🎶 {source}</span><span>🔥 {int(r.get('hypes') or 0)}</span><span>{status}</span></div></div><a href="https://www.youtube.com/watch?v={safe(r["video_id"])}" target="_blank" rel="noopener">YouTube ↗</a></article>')
 ranking=''.join(f'<li><span>{safe(n)}</span><strong>{v}</strong></li>' for n,v in sorted(requesters.items(),key=lambda x:(-x[1],x[0]))[:10]) or '<li><span>Keine Wünsche</span><strong>0</strong></li>'
 return f"""<!doctype html><html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{safe(p['name'])} – Party Recap</title><style>:root{{--card:#141b2d;--line:#283653;--text:#f8fafc;--muted:#9ca9bf;--blue:#38bdf8}}*{{box-sizing:border-box}}body{{margin:0;background:radial-gradient(circle at top,#18264a,#090d18 38%);color:var(--text);font-family:system-ui}}main{{max-width:980px;margin:auto;padding:32px 18px 70px}}.hero{{text-align:center;padding:42px 22px;background:linear-gradient(135deg,#172554dd,#3b0764cc);border:1px solid #4c5c88;border-radius:28px}}h1{{font-size:clamp(38px,7vw,72px);margin:8px 0}}.hero p{{line-height:1.65;font-size:19px}}.stats{{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin:20px 0}}.stat,.records>div,.panel{{background:var(--card);border:1px solid var(--line);border-radius:18px;padding:18px}}.stat strong,.stat small,.records span,.records strong,.records small{{display:block}}.stat strong{{font-size:25px;margin:7px 0}}small,p{{color:var(--muted)}}.records{{display:grid;grid-template-columns:repeat(2,1fr);gap:12px}}.panel{{margin-top:20px}}.track{{display:grid;grid-template-columns:34px 48px 72px 1fr auto;gap:10px;align-items:center;padding:13px 0;border-top:1px solid var(--line)}}.track img{{width:72px;aspect-ratio:16/9;object-fit:cover;border-radius:9px}}.track h3,.track p{{margin:0}}.number,.time,a{{color:var(--blue);font-weight:700}}.meta{{display:flex;gap:8px;flex-wrap:wrap;margin-top:8px;font-size:12px}}.meta span{{background:#1f2937;padding:4px 8px;border-radius:99px}}.ranking{{list-style:none;padding:0}}.ranking li{{display:flex;justify-content:space-between;padding:10px;border-top:1px solid var(--line)}}footer{{text-align:center;color:var(--muted);margin-top:34px}}@media(max-width:700px){{.stats{{grid-template-columns:repeat(2,1fr)}}.records{{grid-template-columns:1fr}}.track{{grid-template-columns:30px 42px 1fr}}.track img{{display:none}}.track>a{{grid-column:3}}}}@media print{{body{{background:white;color:#111}}.hero,.stat,.records>div,.panel{{background:white;color:#111}}}}</style></head><body><main><header class="hero"><div style="font-size:52px">🎉</div><h1>{safe(p['name'])}</h1><p>Hier ist die Playlist unserer <strong>{safe(p['name'])}</strong> vom <strong>{date_text}</strong>.<br>Losgelegt haben wir um <strong>{start_text}</strong> und <strong>{duration_text(seconds)}</strong> durchgehalten.<br>Danke für den schönen Abend! 🍻🎵</p></header><div class="stats">{cards_html}</div>{records}<section class="panel"><h2>🏅 Wunschgeber-Ranking</h2><ol class="ranking">{ranking}</ol></section><section class="panel"><h2>🎶 Unsere Playlist</h2>{''.join(tracks) if tracks else '<p>Keine gespielten Titel vorhanden.</p>'}</section><footer>Erstellt mit PartyQueue · Party Recap V5.1.1-dev.3</footer></main></body></html>"""

def recap_pdf(p,rows):
 out=io.BytesIO();doc=SimpleDocTemplate(out,pagesize=A4,rightMargin=16*mm,leftMargin=16*mm,topMargin=15*mm,bottomMargin=15*mm,title=f"{p['name']} - Party Recap",author='PartyQueue')
 styles=getSampleStyleSheet();styles.add(ParagraphStyle(name='RecapTitle',parent=styles['Title'],fontName='Helvetica-Bold',fontSize=24,leading=29,textColor=colors.HexColor('#172554'),alignment=TA_CENTER,spaceAfter=8));styles.add(ParagraphStyle(name='Intro',parent=styles['BodyText'],fontSize=11,leading=16,alignment=TA_CENTER,spaceAfter=12));styles.add(ParagraphStyle(name='Small',parent=styles['BodyText'],fontSize=8,leading=10));styles.add(ParagraphStyle(name='Song',parent=styles['BodyText'],fontSize=9,leading=11));styles.add(ParagraphStyle(name='Section',parent=styles['Heading2'],fontSize=15,leading=18,textColor=colors.HexColor('#172554'),spaceBefore=10,spaceAfter=7))
 start=next((local_time(r.get('started_at') or r.get('created_at')) for r in rows if local_time(r.get('started_at') or r.get('created_at'))),local_time(p.get('started_at')));end=local_time(p.get('ended_at')) or next((local_time(r.get('finished_at')) for r in reversed(rows) if r.get('finished_at')),None) or datetime.now(ZoneInfo(settings.tz));seconds=max(0,(end-start).total_seconds()) if start else 0
 requests=[r for r in rows if r['source']=='request'];played=[r for r in rows if r['status']=='played'];skipped=[r for r in rows if r['status']=='skipped'];requesters={};artists={}
 for r in requests:
  n=(r.get('requested_by') or 'Gast').strip() or 'Gast';requesters[n]=requesters.get(n,0)+1
 for r in rows:
  n=(r.get('channel') or 'Unbekannt').strip() or 'Unbekannt';artists[n]=artists.get(n,0)+1
 top_req=max(requesters.items(),key=lambda x:(x[1],x[0])) if requesters else ('-',0);top_artist=max(artists.items(),key=lambda x:(x[1],x[0])) if artists else ('-',0);top_vote=max(rows,key=lambda r:(r.get('votes') or 0,r.get('title') or''),default=None);votes=sum(int(r.get('votes') or 0) for r in rows);hypes=sum(int(r.get('hypes') or 0) for r in rows);top_hype=max(rows,key=lambda r:(r.get('hypes') or 0,r.get('title') or''),default=None);date_text=start.strftime('%d.%m.%Y') if start else 'ohne Datum';start_text=start.strftime('%H:%M Uhr') if start else 'unbekannter Uhrzeit'
 story=[Paragraph(xml_escape(p['name']),styles['RecapTitle']),Paragraph(f"Hier ist die Playlist unserer <b>{xml_escape(p['name'])}</b> vom <b>{date_text}</b>.<br/>Losgelegt haben wir um <b>{start_text}</b> und <b>{duration_text(seconds)}</b> durchgehalten.<br/>Danke fuer den schoenen Abend!",styles['Intro'])]
 stats=[['Titel gespielt',str(len(played)),'Wuensche',str(len(requests))],['Upvotes',str(votes),'Wunschgeber',str(len(requesters))],['Partydauer',duration_text(seconds),'Hypes',str(hypes)]];t=Table(stats,colWidths=[36*mm,25*mm,36*mm,35*mm],hAlign='CENTER');t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,-1),colors.HexColor('#eef2ff')),('TEXTCOLOR',(0,0),(-1,-1),colors.HexColor('#172554')),('FONTNAME',(0,0),(-1,-1),'Helvetica-Bold'),('FONTSIZE',(0,0),(-1,-1),9),('GRID',(0,0),(-1,-1),0.4,colors.HexColor('#cbd5e1')),('BOX',(0,0),(-1,-1),0.8,colors.HexColor('#64748b')),('VALIGN',(0,0),(-1,-1),'MIDDLE'),('ALIGN',(1,0),(1,-1),'CENTER'),('ALIGN',(3,0),(3,-1),'CENTER'),('TOPPADDING',(0,0),(-1,-1),7),('BOTTOMPADDING',(0,0),(-1,-1),7)]));story.extend([t,Spacer(1,5*mm),Paragraph('Rekorde',styles['Section'])])
 record_data=[['Meiste Wuensche',f'{top_req[0]} ({top_req[1]})'],['Meiste Upvotes',f"{top_vote['title']} ({int(top_vote.get('votes') or 0)})" if top_vote else '-'],['Top-Kuenstler/Kanal',f'{top_artist[0]} ({top_artist[1]})'],['Hype des Abends',f"{top_hype['title']} ({int(top_hype.get('hypes') or 0)})" if top_hype else '-']];rt=Table(record_data,colWidths=[48*mm,112*mm]);rt.setStyle(TableStyle([('BACKGROUND',(0,0),(0,-1),colors.HexColor('#172554')),('TEXTCOLOR',(0,0),(0,-1),colors.white),('FONTNAME',(0,0),(0,-1),'Helvetica-Bold'),('GRID',(0,0),(-1,-1),0.4,colors.HexColor('#cbd5e1')),('VALIGN',(0,0),(-1,-1),'MIDDLE'),('TOPPADDING',(0,0),(-1,-1),6),('BOTTOMPADDING',(0,0),(-1,-1),6)]));story.extend([rt,Spacer(1,4*mm),Paragraph('Wunschgeber-Ranking',styles['Section'])])
 rank=[['#','Name','Wuensche']]+[[str(i),xml_escape(n),str(v)] for i,(n,v) in enumerate(sorted(requesters.items(),key=lambda x:(-x[1],x[0]))[:10],1)];rankt=Table(rank,colWidths=[12*mm,120*mm,28*mm],repeatRows=1);rankt.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#2563eb')),('TEXTCOLOR',(0,0),(-1,0),colors.white),('FONTNAME',(0,0),(-1,0),'Helvetica-Bold'),('GRID',(0,0),(-1,-1),0.35,colors.HexColor('#cbd5e1')),('ALIGN',(0,0),(0,-1),'CENTER'),('ALIGN',(2,0),(2,-1),'CENTER'),('TOPPADDING',(0,0),(-1,-1),5),('BOTTOMPADDING',(0,0),(-1,-1),5)]));story.extend([rankt,PageBreak(),Paragraph('Unsere Playlist',styles['Section'])])
 tracks=[['#','Zeit','Titel / Kanal','Wunschgeber','Votes']]
 for i,r in enumerate(rows,1):
  d=local_time(r.get('started_at') or r.get('created_at'));clock=d.strftime('%H:%M') if d else '-';who=r.get('requested_by') if r['source']=='request' else 'Grundplaylist';status='uebersprungen' if r['status']=='skipped' else 'gespielt';tracks.append([str(i),clock,Paragraph(f"<b>{xml_escape(r['title'])}</b><br/><font color='#64748b'>{xml_escape(r.get('channel') or '')} - {status} - Hype {int(r.get('hypes') or 0)}</font>",styles['Song']),Paragraph(xml_escape(who or ''),styles['Small']),str(int(r.get('votes') or 0))])
 tt=Table(tracks,colWidths=[10*mm,16*mm,81*mm,37*mm,16*mm],repeatRows=1);tt.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#172554')),('TEXTCOLOR',(0,0),(-1,0),colors.white),('FONTNAME',(0,0),(-1,0),'Helvetica-Bold'),('FONTSIZE',(0,0),(-1,0),8),('GRID',(0,0),(-1,-1),0.3,colors.HexColor('#cbd5e1')),('VALIGN',(0,0),(-1,-1),'MIDDLE'),('ALIGN',(0,0),(1,-1),'CENTER'),('ALIGN',(4,0),(4,-1),'CENTER'),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#f8fafc')]),('TOPPADDING',(0,0),(-1,-1),4),('BOTTOMPADDING',(0,0),(-1,-1),4)]));story.append(tt)
 def footer(canvas,doc):canvas.saveState();canvas.setFont('Helvetica',8);canvas.setFillColor(colors.HexColor('#64748b'));canvas.drawString(16*mm,8*mm,'Erstellt mit PartyQueue V5.1.1-dev.3');canvas.drawRightString(A4[0]-16*mm,8*mm,f'Seite {doc.page}');canvas.restoreState()
 doc.build(story,onFirstPage=footer,onLaterPages=footer);out.seek(0);return out

@app.get('/api/party/{pid}/export/{fmt}')
async def export(pid:int,fmt:str,x_admin_password:str=Header(default='')):
 au(x_admin_password)
 with conn() as c:
  pr=c.execute('SELECT * FROM parties WHERE id=?',(pid,)).fetchone()
  if not pr:raise HTTPException(404,'Party nicht gefunden')
  p=dict(pr);rows=[dict(r) for r in c.execute("SELECT queue.created_at,queue.started_at,queue.finished_at,queue.title,queue.channel,queue.thumbnail,queue.duration_seconds,queue.video_id,queue.source,queue.requested_by,queue.votes,queue.target_tv,queue.status,(SELECT COUNT(*) FROM hype_votes hv WHERE hv.queue_id=queue.id) hypes FROM queue WHERE party_id=? AND status IN ('played','skipped') ORDER BY COALESCE(started_at,created_at),id",(pid,))]
 if fmt=='json':return StreamingResponse(io.BytesIO(json.dumps({'party':p,'tracks':rows},ensure_ascii=False,indent=2).encode()),media_type='application/json')
 if fmt=='csv':
  o=io.StringIO();w=csv.DictWriter(o,fieldnames=rows[0].keys() if rows else ['title']);w.writeheader();w.writerows(rows);return StreamingResponse(io.BytesIO(o.getvalue().encode('utf-8-sig')),media_type='text/csv')
 if fmt=='m3u':return PlainTextResponse('#EXTM3U\n'+''.join(f"#EXTINF:-1,{r['title']}\nhttps://www.youtube.com/watch?v={r['video_id']}\n" for r in rows))
 if fmt=='html':return HTMLResponse(recap_html(p,rows))
 if fmt=='pdf':return StreamingResponse(recap_pdf(p,rows),media_type='application/pdf',headers={'Content-Disposition':f'attachment; filename=party-recap-{pid}.pdf'})
 raise HTTPException(400,'Format unbekannt')

