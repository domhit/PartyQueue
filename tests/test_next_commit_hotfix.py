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
