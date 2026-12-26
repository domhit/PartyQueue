from fastapi.testclient import TestClient
from app import main

def test_theme_public_and_auth(tmp_path,monkeypatch):
 from app import db
 monkeypatch.setattr(db,'DB',tmp_path/'test.db')
 db.init_db()
 monkeypatch.setattr(main,'THEME_ROOT',tmp_path/'themes')
 with TestClient(main.app) as client:
  r=client.get('/api/theme')
  assert r.status_code==200 and r.json()['active']=='wasteland'
  r=client.put('/api/admin/theme',json={'active':'doom'})
  assert r.status_code in (401,403)
  assert client.get('/api/theme/asset/../font').status_code in (404,422)
