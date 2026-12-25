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
