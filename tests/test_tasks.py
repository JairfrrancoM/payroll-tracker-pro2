import pytest
import sys, os
# ensure project root is on sys.path for pytest
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from app import app
from database import init_db, get_connection


@pytest.fixture(autouse=True)
def setup_db(tmp_path):
    # use the existing DB file (seed_data already ran in this workspace), but ensure tables exist
    init_db()
    yield


def login_as_admin(client):
    with client.session_transaction() as sess:
        sess['user'] = {'id': 1, 'name': 'Mateo', 'email': 'mateo@empresa.com', 'role': 'admin'}
        sess['csrf_token'] = 'testtoken'


def test_create_and_flow():
    client = app.test_client()
    login_as_admin(client)

    # create task
    rv = client.post('/create', data={'title': 'Test', 'employee_id': '1', 'client_id': '1', 'description': 'desc', 'vencimiento':'2025-12-31', 'csrf_token': 'testtoken'})
    assert rv.status_code in (302, 200)

    # list tasks
    rv = client.get('/tasks')
    assert rv.status_code == 200
    data = rv.get_json()
    assert isinstance(data, list)
    assert any(t['title'] == 'Test' for t in data)

    # pick the created task id
    tid = next(t['id'] for t in data if t['title'] == 'Test')

    # start
    rv = client.post(f'/start/{tid}', data={'csrf_token':'testtoken'})
    assert rv.status_code in (302, 200)

    # pause
    rv = client.post(f'/pause/{tid}', data={'csrf_token':'testtoken'})
    assert rv.status_code in (302, 200)

    # resume
    rv = client.post(f'/resume/{tid}', data={'csrf_token':'testtoken'})
    assert rv.status_code in (302, 200)

    # finish
    rv = client.post(f'/finish/{tid}', data={'csrf_token':'testtoken'})
    assert rv.status_code in (302, 200)

    # final check
    rv = client.get('/tasks')
    data = rv.get_json()
    t = next(tt for tt in data if tt['id'] == tid)
    assert t['state'] == 'finished'
    assert t['total_seconds'] >= 0
