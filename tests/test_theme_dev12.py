from app import main,db
from fastapi.testclient import TestClient
def test_theme_settings_are_per_skin(tmp_path,monkeypatch):
 monkeypatch.setattr(db,'DB',tmp_path/'test.db');db.init_db()
 monkeypatch.setattr(main,'THEME_ROOT',tmp_path/'themes')
 with TestClient(main.app) as c:
  h={'x-admin-password':main.settings.admin_password}
  a=c.put('/api/admin/theme',headers=h,json={'active':'wasteland','scanlines':True,'crt':True,'scanline_opacity':0.12,'transliterate':{'wasteland':{'display':True,'ui':False}}})
  assert a.status_code==200 and a.json()['transliterate']['wasteland']['display']
  b=c.put('/api/admin/theme',headers=h,json={'active':'inferno','scanlines':False,'crt':False,'scanline_opacity':0.04})
  assert b.status_code==200 and not b.json()['scanlines']
  c.put('/api/admin/theme',headers=h,json={'active':'wasteland','scanlines':True,'crt':True,'scanline_opacity':0.12})
  assert c.get('/api/theme').json()['transliterate']['wasteland']['display']
