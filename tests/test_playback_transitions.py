# From test_next_commit_hotfix.py
import asyncio
from unittest.mock import patch
import app.main as m

def test_commit_in_window_ready_full():
 m.next_commit=None;m.pqms_commit_window_logged.clear();m.pqms_commit_no_ready_logged.clear()
 calls=[]
 async def request(path,payload):calls.append((path,payload));return {'ok':True}
 p={'id':4};row={'video_id':'A'}
 status={'current':'A','play_duration_seconds':139.87,'play_position_seconds':136,'items':{'B':{'state':'READY_FULL'}}}
 with patch.object(m,'ensure_queue_candidates',return_value=[{'id':17,'video_id':'B'}]),patch.object(m,'pqms_request',new=request):
  asyncio.run(m.pqms_commit_if_due(status,p,row))
  asyncio.run(m.pqms_commit_if_due(status,p,row))
 assert calls==[('/api/next/commit',{'current':'A','next':'B'})]
 assert m.next_commit['queue_id']==17
 m.next_commit=None

def test_no_commit_before_window():
 m.next_commit=None
 calls=[]
 async def request(path,payload):calls.append(path)
 with patch.object(m,'pqms_request',new=request):
  asyncio.run(m.pqms_commit_if_due({'current':'A','play_duration_seconds':140,'play_position_seconds':120},{'id':4},{'video_id':'A'}))
 assert not calls

def test_monitor_actually_calls_commit_helper():
 import inspect
 source=inspect.getsource(m.pqms_monitor)
 assert 'await pqms_commit_if_due(state,p,row)' in source


# From test_transition_reconcile_dev5.py
import asyncio
from unittest.mock import patch
from app import main as m,db

def test_committed_transition_reconciles_database(tmp_path,monkeypatch):
 monkeypatch.setattr(db,'DB',tmp_path/'pq.db')
 db.init_db()
 with db.conn() as c:
  c.execute("INSERT INTO parties(id,name,playlist_id,allowed_devices,default_tv,active) VALUES(9,'Test',1,'pqms','pqms',1)")
  c.execute("INSERT INTO queue(id,video_id,title,target_tv,position,status,party_id) VALUES(100,'AAAA','A','pqms',0,'playing',9)")
  c.execute("INSERT INTO queue(id,video_id,title,target_tv,position,status,party_id) VALUES(101,'BBBB','B','pqms',1,'queued',9)")
 m.next_commit={'party_id':9,'current':'AAAA','next':'BBBB','queue_id':101}
 async def noop():pass
 with patch.object(m,'cast',new=noop):
  assert asyncio.run(m.pqms_reconcile_current({'current':'BBBB'},{'id':9}))
 with db.conn() as c:
  assert c.execute('SELECT status FROM queue WHERE id=100').fetchone()[0]=='played'
  assert c.execute('SELECT status FROM queue WHERE id=101').fetchone()[0]=='playing'
 assert m.next_commit is None
