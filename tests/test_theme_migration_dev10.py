from app import main,db

def test_legacy_theme_and_font_migration(tmp_path,monkeypatch):
 monkeypatch.setattr(db,'DB',tmp_path/'test.db')
 db.init_db()
 monkeypatch.setattr(main,'THEME_ROOT',tmp_path/'themes')
 monkeypatch.setattr(main,'_theme_migrated',False)
 old=tmp_path/'themes'/'fallout';old.mkdir(parents=True)
 (old/'font').write_bytes(b'oldfont');(old/'font.mime').write_text('font/woff2')
 (old/'background').write_bytes(b'picture')
 with db.conn() as c:c.execute("INSERT INTO settings_store(key,value) VALUES('theme_active','fallout')")
 cfg=main.theme_config()
 assert cfg['active']=='wasteland'
 assert (tmp_path/'themes'/'wasteland'/'font_display').read_bytes()==b'oldfont'
 assert (tmp_path/'themes'/'wasteland'/'font_ui').read_bytes()==b'oldfont'
 assert (tmp_path/'themes'/'wasteland'/'background').read_bytes()==b'picture'
