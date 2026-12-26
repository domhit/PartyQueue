from app import main,db
from fastapi.testclient import TestClient
def test_independent_font_transliteration(tmp_path,monkeypatch):
 monkeypatch.setattr(db,'DB',tmp_path/'test.db');db.init_db()
 monkeypatch.setattr(main,'THEME_ROOT',tmp_path/'themes')
 with TestClient(main.app) as c:
  h={'x-admin-password':main.settings.admin_password}
  r=c.put('/api/admin/theme',headers=h,json={'active':'neongrid','transliterate':{'neongrid':{'display':True,'ui':False}}})
  assert r.status_code==200
  assert r.json()['transliterate']['neongrid']=={'display':True,'ui':False}
  r=c.put('/api/admin/theme',headers=h,json={'active':'wasteland','transliterate':{'wasteland':{'display':False,'ui':True}}})
  assert r.status_code==200
  assert c.get('/api/theme').json()['transliterate']['neongrid']=={'display':True,'ui':False}
  assert c.get('/api/theme').json()['transliterate']['wasteland']=={'display':False,'ui':True}
