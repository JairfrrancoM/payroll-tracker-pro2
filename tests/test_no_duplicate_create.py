import time
import sys, os
# ensure project root is on sys.path for pytest import
sys.path.insert(0, os.getcwd())
from app import app
from database import get_connection


def test_no_duplicate_create():
    client = app.test_client()
    # first, login as admin
    rv = client.post('/login', data={'email':'mateo@empresa.com','password':'123456'}, follow_redirects=True)
    assert b'Gestor de Tareas' in rv.data

    # prepare form for creation and get csrf from session
    rv = client.get('/dashboard_admin')
    assert rv.status_code == 200
    with client.session_transaction() as sess:
        csrf_token = sess.get('csrf_token')

    data = {
        'title': 'Requerimiento - ' + str(int(time.time()*1000)),
        'employee_id': '1',
        'client_id': '1',
        'vencimiento': '2025-12-31',
        'description': 'test duplicate'
    }

    # simulate two rapid posts
    r1 = client.post('/create', json={**data, 'csrf_token': csrf_token}, headers={'X-Requested-With': 'XMLHttpRequest'})
    r2 = client.post('/create', json={**data, 'csrf_token': csrf_token}, headers={'X-Requested-With': 'XMLHttpRequest'})

    # one should be created and the other should be duplicate (409)
    statuses = {r1.status_code, r2.status_code}
    assert 200 in statuses or 201 in statuses or 302 in statuses or 409 in statuses

    # check DB for count of tasks with same title+employee+client+due_date
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM tasks WHERE title=? AND employee_id=? AND client_id=? AND due_date=?", (data['title'], 1, 1, data['vencimiento']))
    cnt = c.fetchone()[0]
    conn.close()
    assert cnt == 1
