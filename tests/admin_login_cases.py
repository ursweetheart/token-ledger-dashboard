"""Admin login: account file, sessions, lockout and the routes that accept a session."""
import json
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from backend import admin_auth
from backend.connection_api import router as connection_router
from connection_auth_cases import settings

PASSWORD = 'mật-khẩu-dài'


class Clock:
    now = 1000.0
    def __call__(self): return self.now


@pytest.fixture
def auth(tmp_path):
    path = tmp_path/'account.json'
    path.write_text(json.dumps(admin_auth.make_account('Admin', PASSWORD)))
    return admin_auth.AdminAuth(str(path), Clock())


def client(auth):
    app = FastAPI()
    app.include_router(admin_auth.build_router(auth))
    app.include_router(connection_router(settings(), auth.user))
    return TestClient(app)


def post(c, username='admin', password=PASSWORD):
    return c.post('/api/auth/login', json={'username': username, 'password': password})


def test_login_then_logout(auth):
    c = client(auth)
    body = post(c).json()
    assert body['username'] == 'Admin' and auth.user(body['token']) == 'Admin'
    assert c.post('/api/auth/logout', headers={'Authorization': 'Bearer ' + body['token']}).status_code == 204
    assert auth.user(body['token']) is None


def test_file_holds_no_password(auth):
    assert PASSWORD not in json.dumps(json.load(open(auth.path)), ensure_ascii=False)


def test_decomposed_vietnamese_password_matches(auth):
    import unicodedata
    assert auth.login('admin', unicodedata.normalize('NFD', PASSWORD))


@pytest.mark.parametrize('username,password', [('admin', 'sai-mat-khau'), ('khac', PASSWORD), ('', '')])
def test_wrong_credentials(auth, username, password):
    assert post(client(auth), username, password).status_code == 401


@pytest.mark.parametrize('body', [{}, {'username': 'admin'}, {'username': 1, 'password': 'x'},
                                  {'username': 'admin', 'password': 'x' * 5000}])
def test_malformed_body(auth, body):
    assert client(auth).post('/api/auth/login', json=body).status_code == 422


def test_five_failures_lock_even_the_right_password_for_15_minutes(auth):
    c = client(auth)
    live = post(c).json()['token']
    assert [post(c, password='sai').status_code for _ in range(5)] == [401] * 4 + [429]
    refused = post(c)
    assert refused.status_code == 429 and 0 < int(refused.headers['Retry-After']) <= 901
    assert auth.user(live) == 'Admin'
    auth.clock.now += 15 * 60 + 1
    assert post(c).status_code == 200


def test_success_resets_the_counter(auth):
    c = client(auth)
    for _ in range(2):
        assert [post(c, password='sai').status_code for _ in range(4)] == [401] * 4
        assert post(c).status_code == 200


def test_session_expires_after_eight_hours(auth):
    token = auth.login('admin', PASSWORD)[0]
    auth.clock.now += 8 * 3600 - 1
    assert auth.user(token) == 'Admin'
    auth.clock.now += 1
    assert auth.user(token) is None


def test_password_change_ends_old_sessions(auth):
    token = auth.login('admin', PASSWORD)[0]
    with open(auth.path, 'w') as file:
        json.dump(admin_auth.make_account('Admin', 'mat-khau-moi-1'), file)
    assert auth.user(token) is None
    assert auth.login('admin', PASSWORD) is None and auth.login('admin', 'mat-khau-moi-1')


@pytest.mark.parametrize('content', [None, '', '{}', '[]', '{"username":"admin","salt":"","hash":""}'])
def test_missing_or_broken_account_file_disables_login(auth, tmp_path, content):
    path = tmp_path/'other.json'
    if content is not None: path.write_text(content)
    auth.path = str(path)
    assert post(client(auth)).status_code == 503


@pytest.mark.parametrize('username,password', [('ab', PASSWORD), ('có dấu', PASSWORD), ('admin', 'ngan')])
def test_account_rules(username, password):
    with pytest.raises(ValueError): admin_auth.make_account(username, password)


def test_session_opens_connection_admin_and_is_the_audit_actor(auth, monkeypatch):
    from backend.connection_store import ConnectionStore
    actors = []
    monkeypatch.setattr(ConnectionStore, 'save', lambda self, p, r, actor: actors.append(actor) or {})
    def profile(self, code): raise KeyError(code)
    monkeypatch.setattr(ConnectionStore, 'profile', profile)
    body = {'expected_revision': 0, 'profile': {'code': 'new-agent', 'name': 'New', 'user_mode': 'single',
            'reporting_start_date': '2026-09-26', 'active': True, 'secret_ref': 'KEY_MANAGED_TEST',
            'models': [{'upstream': 'gemini/test'}], 'budget': {'mode': 'finite', 'usd': 1},
            'quota_response_mode': 'batch'}}
    c = client(auth)
    headers = {'Authorization': 'Bearer ' + post(c).json()['token']}
    assert c.post('/api/gateway-connections', json=body, headers=headers).status_code == 200
    assert c.post('/api/gateway-connections', json=body, headers={'Authorization': 'Bearer admin-only'}).status_code == 200
    assert actors == ['Admin', 'connection-admin']
    assert c.post('/api/gateway-connections', json={}, headers={'Authorization': 'Bearer reader-only'}).status_code == 403
    assert c.post('/api/gateway-connections', json={}, headers={'Authorization': 'Bearer nope'}).status_code == 401


def test_main_accepts_session_and_dashboard_key(auth, monkeypatch):
    monkeypatch.setenv('DASHBOARD_KEY', 'reader-only')
    monkeypatch.setenv('QUOTA_DISABLED', '1')
    monkeypatch.setenv('CONNECTIONS_ENABLED', '0')
    from backend import main
    from fastapi.security import HTTPAuthorizationCredentials as Cred
    monkeypatch.setattr(main, 'admin', auth)
    token = auth.login('admin', PASSWORD)[0]
    who = main.caller(Cred(scheme='Bearer', credentials=token))
    assert (who.kind, who.name) == ('user', 'Admin')
    assert main.caller(Cred(scheme='Bearer', credentials='reader-only')).kind == 'shared_key'
    with pytest.raises(main.HTTPException): main.caller(Cred(scheme='Bearer', credentials='nope'))


def test_pricing_history_records_the_admin_name():
    from types import SimpleNamespace
    from backend.pricing import principal
    assert principal(SimpleNamespace(kind='user', name='Admin')) == 'Admin'
    assert principal(SimpleNamespace(kind='shared_key', name='dashboard')) == 'shared_key'
