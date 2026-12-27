from app import main
from app.db import init_db,conn
from unittest.mock import patch

def test_shuffle_cycle_and_guest_play(tmp_path,monkeypatch):
 from app import db
 monkeypatch.setattr(db,'DB',tmp_path/'shuffle.db');init_db()
 p={'id':1,'playlist_id':1,'playlist_enabled':1,'upvote_sort':1}
 with conn() as c:
  c.execute("INSERT INTO parties(id,name,playlist_id,allowed_devices,default_tv,active) VALUES(1,'Test',1,'pqms','pqms',1)")
  for i in range(3):c.execute('INSERT INTO playlist_items(playlist_id,video_id,title,position) VALUES(1,?,?,?)',(f'v{i}',f'Title{i}',i))
  first=main.shuffle_available(c,p,'pqms',set())
  assert len(first)==3
  main.shuffle_mark_played(c,p,'pqms','v1')
  assert {r['video_id'] for r in main.shuffle_available(c,p,'pqms',set())}=={'v0','v2'}
  main.shuffle_mark_played(c,p,'pqms','v0')
  main.shuffle_mark_played(c,p,'pqms','v2')
  assert len(main.shuffle_available(c,p,'pqms',set()))==3
  assert c.execute('SELECT cycle FROM base_shuffle_state WHERE party_id=1').fetchone()[0]==2

def test_guest_request_blocks_ready_base():
 candidates=[{'video_id':'guest','source':'request'},{'video_id':'base','source':'base'}]
 states={'guest':{'state':'PREPARING'},'base':{'state':'READY_FULL'}}
 with patch.object(main,'debug_event'):
  assert main.choose_ready_candidate(candidates,states,'pqms') is None
  states['guest']['state']='READY_FULL'
  assert main.choose_ready_candidate(candidates,states,'pqms')['video_id']=='guest'
