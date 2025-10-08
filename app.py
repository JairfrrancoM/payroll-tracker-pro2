from flask import Flask, render_template, request, redirect, url_for, session
from database import get_user_by_email, get_all_tasks
from werkzeug.security import check_password_hash
from database import create_task, list_tasks_detailed, update_task_field, get_task
from database import get_connection
import datetime
from flask import send_file, jsonify
from flask import request as flask_request
import io
import pandas as pd
from flask import render_template

app = Flask(__name__)
app.secret_key = "supersecretkey"


@app.route("/")
def home():
    if "user" in session:
        role = session["user"]["role"]
        return redirect(url_for("dashboard_admin" if role == "admin" else "dashboard_employee"))
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form["email"]
        password = request.form["password"]

        user = get_user_by_email(email)

        if user and check_password_hash(user[3], password):
            session["user"] = {
                "id": user[0],
                "name": user[1],
                "email": user[2],
                "role": user[4]
            }
            # generate a simple CSRF token for the session
            import secrets
            session['csrf_token'] = secrets.token_urlsafe(16)

            if user[4] == "admin":
                return redirect(url_for("dashboard_admin"))
            else:
                return redirect(url_for("dashboard_employee"))

        return render_template("login.html", error="Credenciales incorrectas")

    return render_template("login.html")


@app.route("/dashboard_admin")
def dashboard_admin():
    if "user" not in session or session["user"]["role"] != "admin":
        return redirect(url_for("login"))

    # fetch employees and clients for selects
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT id, name FROM employees")
    employees = c.fetchall()
    c.execute("SELECT id, name FROM clients")
    clients = c.fetchall()
    conn.close()

    tasks = list_tasks_detailed()
    return render_template("dashboard_admin.html", user=session["user"], tasks=tasks, employees=employees, clients=clients)


@app.route("/dashboard_employee")
def dashboard_employee():
    if "user" not in session or session["user"]["role"] != "empleado":
        return redirect(url_for("login"))

    return render_template("dashboard_employee.html", user=session["user"])


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


# Create a new task
@app.route('/create', methods=['POST'])
def create():
    # only admin can create tasks
    if 'user' not in session or session['user'].get('role') != 'admin':
        return ("Forbidden", 403)
    # validate csrf (allow form or JSON)
    j = None
    try:
        j = flask_request.get_json(silent=True)
    except Exception:
        j = None
    token = flask_request.form.get('csrf_token') or (j and j.get('csrf_token'))
    if session.get('csrf_token') != token:
        return ("Invalid CSRF", 403)
    title = request.form.get('title')
    employee_id = request.form.get('employee_id')
    client_id = request.form.get('client_id')
    description = request.form.get('description', '')

    create_task(title, description, employee_id if employee_id else None, client_id if client_id else None)
    if flask_request.headers.get('X-Requested-With') == 'XMLHttpRequest' or flask_request.is_json:
        return jsonify({'status':'created'})
    return redirect(url_for('dashboard_admin'))


# Start a task (set status running and start_time)
@app.route('/start/<int:task_id>', methods=['POST'])
def start(task_id):
    if 'user' not in session or session['user'].get('role') != 'admin':
        return ("Forbidden", 403)
    # CSRF check (allow form or JSON)
    j = None
    try:
        j = flask_request.get_json(silent=True)
    except Exception:
        j = None
    token = flask_request.form.get('csrf_token') or (j and j.get('csrf_token'))
    if session.get('csrf_token') != token:
        return ("Invalid CSRF", 403)

    t = get_task(task_id)
    if not t:
        return ("Not found", 404)
    # set start_time to now (ISO) and status running
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    update_task_field(task_id, 'start_time', now)
    update_task_field(task_id, 'status', 'running')
    if flask_request.headers.get('X-Requested-With') == 'XMLHttpRequest' or flask_request.is_json:
        # render actions HTML for this task so frontend can replace cell in-place
        t = get_task(task_id)
        task_dict = list_tasks_detailed()
        task_obj = next((x for x in task_dict if x['id'] == task_id), None)
        action_html = render_template('_render_actions.html', task=task_obj)
        return jsonify({'status':'running','id':task_id, 'action_html': action_html, 'total_time_fmt': task_obj.get('total_time_fmt'), 'state': task_obj.get('state')})
    return redirect(url_for('dashboard_admin'))


@app.route('/pause/<int:task_id>', methods=['POST'])
def pause(task_id):
    if 'user' not in session or session['user'].get('role') != 'admin':
        return ("Forbidden", 403)
    j = None
    try:
        j = flask_request.get_json(silent=True)
    except Exception:
        j = None
    token = flask_request.form.get('csrf_token') or (j and j.get('csrf_token'))
    if session.get('csrf_token') != token:
        return ("Invalid CSRF", 403)

    t = get_task(task_id)
    if not t:
        return ("Not found", 404)
    # compute elapsed since start and add to accumulated_seconds, clear start_time, set status paused
    start_time = t[5]  # start_time column index may vary; rely on names via query instead
    # safer: query by id again
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT start_time, accumulated_seconds FROM tasks WHERE id = ?", (task_id,))
    row = c.fetchone()
    if row and row[0]:
        try:
            st = datetime.datetime.fromisoformat(row[0])
            diff = int((datetime.datetime.now(datetime.timezone.utc) - st).total_seconds())
            acc = (row[1] or 0) + diff
            c.execute("UPDATE tasks SET accumulated_seconds = ?, start_time = NULL, status = 'paused' WHERE id = ?",
                      (acc, task_id))
            conn.commit()
        except Exception:
            pass
    conn.close()
    if flask_request.headers.get('X-Requested-With') == 'XMLHttpRequest' or flask_request.is_json:
        task_dict = list_tasks_detailed()
        task_obj = next((x for x in task_dict if x['id'] == task_id), None)
        action_html = render_template('_render_actions.html', task=task_obj)
        return jsonify({'status':'paused','id':task_id, 'action_html': action_html, 'total_time_fmt': task_obj.get('total_time_fmt'), 'state': task_obj.get('state')})
    return redirect(url_for('dashboard_admin'))


@app.route('/resume/<int:task_id>', methods=['POST'])
def resume(task_id):
    if 'user' not in session or session['user'].get('role') != 'admin':
        return ("Forbidden", 403)
    j = None
    try:
        j = flask_request.get_json(silent=True)
    except Exception:
        j = None
    token = flask_request.form.get('csrf_token') or (j and j.get('csrf_token'))
    if session.get('csrf_token') != token:
        return ("Invalid CSRF", 403)

    t = get_task(task_id)
    if not t:
        return ("Not found", 404)
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    update_task_field(task_id, 'start_time', now)
    update_task_field(task_id, 'status', 'running')
    if flask_request.headers.get('X-Requested-With') == 'XMLHttpRequest' or flask_request.is_json:
        task_dict = list_tasks_detailed()
        task_obj = next((x for x in task_dict if x['id'] == task_id), None)
        action_html = render_template('_render_actions.html', task=task_obj)
        return jsonify({'status':'running','id':task_id, 'action_html': action_html, 'total_time_fmt': task_obj.get('total_time_fmt'), 'state': task_obj.get('state')})
    return redirect(url_for('dashboard_admin'))


@app.route('/finish/<int:task_id>', methods=['POST'])
def finish(task_id):
    if 'user' not in session or session['user'].get('role') != 'admin':
        return ("Forbidden", 403)
    j = None
    try:
        j = flask_request.get_json(silent=True)
    except Exception:
        j = None
    token = flask_request.form.get('csrf_token') or (j and j.get('csrf_token'))
    if session.get('csrf_token') != token:
        return ("Invalid CSRF", 403)

    # if running, first pause to accumulate
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT start_time, accumulated_seconds FROM tasks WHERE id = ?", (task_id,))
    row = c.fetchone()
    if row and row[0]:
        try:
            st = datetime.datetime.fromisoformat(row[0])
            diff = int((datetime.datetime.now(datetime.timezone.utc) - st).total_seconds())
            acc = (row[1] or 0) + diff
            c.execute("UPDATE tasks SET accumulated_seconds = ?, start_time = NULL, end_time = ?, status = 'finished' WHERE id = ?",
                      (acc, datetime.datetime.now(datetime.timezone.utc).isoformat(), task_id))
            conn.commit()
        except Exception:
            pass
    else:
        c.execute("UPDATE tasks SET status = 'finished', end_time = ? WHERE id = ?", (datetime.datetime.now(datetime.timezone.utc).isoformat(), task_id))
        conn.commit()
    conn.close()

    if flask_request.headers.get('X-Requested-With') == 'XMLHttpRequest' or flask_request.is_json:
        task_dict = list_tasks_detailed()
        task_obj = next((x for x in task_dict if x['id'] == task_id), None)
        action_html = render_template('_render_actions.html', task=task_obj)
        return jsonify({'status':'finished','id':task_id, 'action_html': action_html, 'total_time_fmt': task_obj.get('total_time_fmt'), 'state': task_obj.get('state')})
    return redirect(url_for('dashboard_admin'))


@app.route('/tasks')
def tasks_api():
    tasks = list_tasks_detailed()
    return jsonify(tasks)


@app.route('/export')
def export():
    # export tasks to excel using pandas
    tasks = list_tasks_detailed()
    df = pd.DataFrame([{
        'ID': t['id'], 'Title': t['title'], 'Description': t['description'], 'Employee': t['employee'],
        'Client': t['client'], 'State': t['state'], 'Total': t['total_time_fmt']
    } for t in tasks])
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine='xlsxwriter') as writer:
        df.to_excel(writer, index=False, sheet_name='tasks')
    buf.seek(0)
    return send_file(buf, download_name='tasks.xlsx', as_attachment=True, mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')


if __name__ == "__main__":
    app.run(debug=True)
