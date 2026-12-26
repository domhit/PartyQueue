from pathlib import Path
from fastapi.testclient import TestClient
from app.main import app

STATIC=Path(__file__).resolve().parents[1]/'app'/'static'

def test_guest_no_removed_tv_dom_references():
 js=(STATIC/'guest.js').read_text()
 html=(STATIC/'guest.html').read_text()
 assert "$('#tv').onchange" not in js
 assert "$('#tvChooser')" not in js
 assert "target_tv:'pqms'" in js
 assert 'new WebSocket' in js
 assert 'id="tvChooser"' not in html

def test_debug_no_tv_dropdown():
 assert 'id="debugTv"' not in (STATIC/'host.html').read_text()
 assert "$('#debugTv')" not in (STATIC/'host.js').read_text()

def test_health_version_and_favicon():
 with TestClient(app) as client:
  assert client.get('/api/health').json()['version']=='5.0.0-dev.10'
  assert client.get('/favicon.ico').status_code==200
