import asyncio
from unittest.mock import patch
import pytest
from app import main,db
from app.db import init_db,conn

@pytest.fixture
def demo(tmp_path,monkeypatch):
 monkeypatch.setattr(db,'DB',tmp_path/'demo.db');init_db()
 with conn() as c:
  c.execute("INSERT INTO parties(id,name,playlist_id,allowed_devices,default_tv,active) VALUES(1,'Test',1,'pqms','pqms',1)")
  for i in range(3):c.execute('INSERT INTO playlist_items(playlist_id,video_id,title,position) VALUES(1,?,?,?)',(f'v{i}',f'Title {i}',i))
 return {'id':1,'playlist_id':1,'playlist_enabled':1,'upvote_sort':1,'repeat_window':20}

def test_early_next_cycle_prefetch_and_persistence(demo):
 with conn() as c:
  main.shuffle_available(c,demo,'pqms',set())
  for vid in ('v0','v1'):main.shuffle_mark_played(c,demo,'pqms',vid)
  c.execute("INSERT INTO queue(video_id,title,target_tv,position,party_id,source,status) VALUES('v2','Title 2','pqms',0,1,'base','playing')")
 with patch.object(main,'party',return_value=demo):
  rows=main.ensure_queue_candidates('pqms',20)
  assert {r['video_id'] for r in rows}=={'v0','v1'}
  assert len(main.ensure_queue_candidates('pqms',20))==2
 with conn() as c:
  assert c.execute('SELECT cycle FROM base_shuffle_state WHERE party_id=1').fetchone()[0]==1
  main.shuffle_mark_played(c,demo,'pqms','v2')
  c.execute("UPDATE queue SET status='played' WHERE video_id='v2'")
  main.shuffle_available(c,demo,'pqms',set())
  assert c.execute('SELECT cycle FROM base_shuffle_state WHERE party_id=1').fetchone()[0]==2

def test_request_archive_mark_and_pagination(demo):
 with conn() as c:
  for i in range(55):c.execute("INSERT INTO queue(video_id,title,target_tv,position,party_id,source,status) VALUES(?,?,?,?,1,'request','played')",(f'r{i}',f'Request {i}','pqms',i))
 with patch.object(main,'au'):
  first=asyncio.run(main.request_history(page=1,include_handled=False,q='',x_admin_password='x'))
  assert first['total']==55 and len(first['items'])==50 and first['pages']==2
  second=asyncio.run(main.request_history(page=2,include_handled=False,q='',x_admin_password='x'))
  assert len(second['items'])==5
  marked=asyncio.run(main.request_history_mark(main.RequestArchiveMark(queue_ids=[first['items'][0]['id']]),x_admin_password='x'))
  assert marked['marked']==1
  result=asyncio.run(main.request_history(page=1,include_handled=False,q='',x_admin_password='x'))
  assert result['total']==54
  assert (asyncio.run(main.request_history(page=1,include_handled=True,q='',x_admin_password='x')))['total']==55


def test_cross_cycle_prefers_least_recent(demo):
 with conn() as c:
  for i in range(3):
   c.execute("INSERT INTO queue(video_id,title,target_tv,position,party_id,source,status,finished_at) VALUES(?,?,?,?,1,'base','played',?)",(f'v{i}',f'Title {i}','pqms',i,f'2026-12-28 00:0{i}:00'))
  available=main.shuffle_available(c,demo,'pqms',set())
  assert available[0]['video_id']=='v0'

def test_archive_clear_keeps_recap(demo):
 import asyncio
 with conn() as c:
  c.execute("INSERT INTO queue(video_id,title,target_tv,position,party_id,source,status) VALUES('wish','Wunsch','pqms',0,1,'request','played')")
 with patch.object(main,'au'):
  result=asyncio.run(main.request_history_mark(main.RequestArchiveMark(all_visible=True,party_id=1),x_admin_password='x'))
  assert result['marked']==1
 with conn() as c:
  assert c.execute("SELECT COUNT(*) FROM queue WHERE video_id='wish'").fetchone()[0]==1
  assert c.execute('SELECT COUNT(*) FROM request_archive_handled').fetchone()[0]==1
