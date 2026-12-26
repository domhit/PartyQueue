# From test_theme_dev8.py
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
  r=client.put('/api/admin/theme',json={'active':'not-a-theme'})
  assert r.status_code in (401,403)
  assert client.get('/api/theme/asset/../font').status_code in (404,422)


# From test_theme_dev12.py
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


# From test_theme_dev13.py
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
