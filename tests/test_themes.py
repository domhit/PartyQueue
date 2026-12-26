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


def test_section_icon_slots_are_available_and_authenticated(tmp_path,monkeypatch):
 from app import db
 from fastapi.testclient import TestClient
 monkeypatch.setattr(db,'DB',tmp_path/'theme.db')
 db.init_db()
 monkeypatch.setattr(main,'THEME_ROOT',tmp_path/'themes')
 assert {'join','playing','search_section','wishes'}.issubset(set(main.THEME_ICONS))
 with TestClient(main.app) as client:
  for kind in ('join','playing','search_section'):
   assert client.put(f'/api/admin/theme/icon/wasteland/{kind}',content=b'bad',headers={'Content-Type':'image/png'}).status_code==401
   assert client.get(f'/api/theme/icon/wasteland/{kind}').status_code==404

def test_guest_heading_icons_and_button_slots_are_distinct():
 from pathlib import Path
 static=Path(__file__).resolve().parents[1]/'app'/'static'
 html=(static/'guest.html').read_text()
 css=(static/'themes.css').read_text()
 script=(static/'themes.js').read_text()
 for section in ('join','playing','search','wishes'):
  assert f'data-section="{section}"' in html
 assert 'data-icon-search_section="on"' in css
 assert 'data-icon-wishes="on"' in css
 assert '--icon-search_section' in css
 assert "'search_section'" in script
 assert ':root[data-icon-search="on"] #search:before' in css


def test_new_heading_icon_upload_and_delete(tmp_path,monkeypatch):
 import base64
 from app import db
 from fastapi.testclient import TestClient
 monkeypatch.setattr(db,'DB',tmp_path/'theme.db')
 db.init_db()
 monkeypatch.setattr(main,'THEME_ROOT',tmp_path/'themes')
 png=base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAusB9WrMdwAAAABJRU5ErkJggg==')
 with TestClient(main.app) as client:
  h={'x-admin-password':main.settings.admin_password,'Content-Type':'image/png'}
  for kind in ('join','playing','search_section'):
   r=client.put(f'/api/admin/theme/icon/wasteland/{kind}',headers=h,content=png)
   assert r.status_code==200, r.text
   assert kind in r.json()['icons']['wasteland']
   assert client.get(f'/api/theme/icon/wasteland/{kind}').content==png
   r=client.delete(f'/api/admin/theme/icon/wasteland/{kind}',headers={'x-admin-password':main.settings.admin_password})
   assert r.status_code==200
   assert kind not in r.json()['icons']['wasteland']
