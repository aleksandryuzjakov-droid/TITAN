import re
import sqlite3
import sys
from pathlib import Path
import pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import create_app

@pytest.fixture
def app(tmp_path):
    return create_app({'TESTING': True, 'DATA_DIR': str(tmp_path)})

def token(client):
    return client.get('/api/csrf').json['csrf']

def login(client):
    return client.post('/admin', data={'csrf': token(client), 'password': 'F)jZ@mk*iN8yE0EAZpKsE$a-KMRX~4'})

def lead(client, **kwargs):
    return client.post('/api/requests', json=dict(name='Саша', phone='test@example.invalid', task='Нужен Титан 80×50', **kwargs), headers={'X-CSRF-Token': token(client)})

def test_public_and_private(app):
    c = app.test_client()
    assert c.get('/').status_code == 200
    assert c.get('/assets/js/main.js').status_code == 200
    assert c.get('/admin').status_code == 200
    assert c.get('/admin/').status_code == 200
    assert c.get('/admin/requests').status_code == 302
    for path in ['/private/admin.hash', '/data/titan.sqlite3', '/app.py', '/assets/../private/admin.hash']:
        assert c.get(path).status_code == 404

def test_login_and_logout(app):
    c = app.test_client()
    assert c.post('/admin', data={'password':'wrong'}).status_code == 400
    assert c.post('/admin', data={'csrf':token(c), 'password':'wrong'}).status_code == 401
    assert login(c).status_code == 303
    cookie = c.get_cookie('titan_session')
    assert cookie.http_only and cookie.same_site == 'Lax'
    saved_cookie = cookie.value
    assert c.get('/admin/requests').status_code == 200
    assert c.post('/admin/logout', data={'csrf':token(c)}).status_code == 303
    c.set_cookie('titan_session', saved_cookie)
    assert c.get('/admin/requests').status_code == 302

def test_submission_search_status_and_persistence(app):
    c = app.test_client()
    assert lead(c).status_code == 201
    assert login(c).status_code == 303
    text = c.get('/admin/requests?q=САША').get_data(as_text=True)
    assert 'Саша' in text and 'test@example.invalid' in text and 'Нужен Титан' in text
    assert c.post('/admin/requests/1/status', data={'csrf':token(c),'status':'working'}).status_code == 303
    assert 'Саша' in c.get('/admin/requests?status=working').get_data(as_text=True)
    assert 'Саша' not in c.get('/admin/requests?status=new').get_data(as_text=True)
    assert c.post('/admin/requests/1/status', data={'csrf':token(c),'status':'oops'}).status_code == 400
    app2 = create_app({'TESTING':True,'DATA_DIR':app.config['DATA_DIR']})
    other = app2.test_client()
    assert login(other).status_code == 303
    assert 'Саша' in other.get('/admin/requests').get_data(as_text=True)

def test_validation_csrf_and_xss(app):
    c = app.test_client()
    assert c.post('/api/requests', json={'name':'x'}).status_code == 400
    t = token(c)
    for payload in [[], {'name':42}, {'name':'x','phone':'x'}, {'name':'x'*101,'phone':'123'}]:
        assert c.post('/api/requests', json=payload, headers={'X-CSRF-Token':t}).status_code == 400
    assert c.post('/api/requests', data='x'*17000, headers={'X-CSRF-Token':t}).status_code == 413
    payload = {'name':'<script>alert(1)</script>', 'phone':'123', 'task':"' OR 1=1; --"}
    assert c.post('/api/requests', json=payload, headers={'X-CSRF-Token':t}).status_code == 201
    login(c)
    r = c.get('/admin/requests')
    text = r.get_data(as_text=True)
    assert '<script>alert(1)</script>' not in text
    assert '&lt;script&gt;' in text
    assert r.headers['Cache-Control'] == 'no-store'

def test_rate_limit(app):
    c = app.test_client()
    for _ in range(8):
        assert c.post('/admin', data={'csrf':token(c), 'password':'wrong'}).status_code == 401
    assert login(c).status_code == 429
    visitor = app.test_client()
    for _ in range(10):
        assert lead(visitor).status_code == 201
    assert lead(visitor).status_code == 429

def test_pagination_and_secure_cookie(app):
    with sqlite3.connect(Path(app.config['DATA_DIR'])/'titan.sqlite3') as conn:
        conn.executemany('INSERT INTO leads(created,name,contact,task) VALUES (?,?,?,?)', [('2026-11-26 UTC',f'Клиент {i}','123','Титан') for i in range(35)])
    c = app.test_client()
    login(c)
    assert 'Страница 1 из 2' in c.get('/admin/requests').get_data(as_text=True)
    assert 'Страница 2 из 2' in c.get('/admin/requests?page=2').get_data(as_text=True)
    assert 'Клиент 0' in c.get('/admin/requests?page=2').get_data(as_text=True)
    app.config['SESSION_COOKIE_SECURE'] = True
    r = app.test_client().get('/api/csrf', base_url='https://localhost')
    assert '; Secure;' in r.headers['Set-Cookie']
