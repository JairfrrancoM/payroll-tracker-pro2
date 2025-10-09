import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from app import app
from database import init_db


def setup_function():
    init_db()


def login_with_csrf(client):
    with client.session_transaction() as sess:
        sess['user'] = {'id':1,'name':'Mateo','email':'mateo@empresa.com','role':'admin'}
        sess['csrf_token'] = 'testtoken'


def test_start_ajax():
    client = app.test_client()
    login_with_csrf(client)
    # create a task normal way (include vencimiento)
    client.post('/create', data={'title':'AJAX Test','employee_id':'1','client_id':'1','description':'x','vencimiento':'2025-12-31','csrf_token':'testtoken'})
    rv = client.get('/tasks')
    tasks = rv.get_json()
    tid = next(t['id'] for t in tasks if t['title']=='AJAX Test')
    # call start via AJAX header
    rv = client.post(f'/start/{tid}', headers={'X-Requested-With':'XMLHttpRequest'}, json={'csrf_token':'testtoken'})
    assert rv.status_code == 200
    j = rv.get_json()
    assert j['status'] == 'running'
