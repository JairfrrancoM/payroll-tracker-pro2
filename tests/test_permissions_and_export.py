import io
import sys, os
# ensure project root on path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from app import app


def test_export_endpoint():
    client = app.test_client()
    # no auth needed for export in current implementation
    rv = client.get('/export')
    assert rv.status_code == 200
    assert rv.headers['Content-Type'].startswith('application/vnd.openxmlformats')


def test_create_forbidden_without_admin():
    client = app.test_client()
    # no session -> should be forbidden
    rv = client.post('/create', data={'title':'X','employee_id':'1','client_id':'1','description':'d','csrf_token':'no'})
    assert rv.status_code == 403
