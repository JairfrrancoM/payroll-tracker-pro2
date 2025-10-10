from flask import Flask, render_template, request, redirect, url_for, session
from database import get_user_by_email, get_all_tasks
from werkzeug.security import check_password_hash, generate_password_hash
from database import create_task, list_tasks_detailed, update_task_field, get_task, insert_employee, insert_client, insert_user
from database import get_connection
import datetime
from flask import send_file, jsonify
from flask import request as flask_request
import io
import pandas as pd
from flask import render_template
from flask import Response

import os
import secrets as _secrets

app = Flask(__name__)
# Prefer an environment-provided secret in production. If not set, generate a random one for this process.
# NOTE: For persistent sessions across restarts set FLASK_SECRET env var.
app.secret_key = os.environ.get('FLASK_SECRET') or _secrets.token_urlsafe(32)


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

        # rely on database init to create default accounts; do not create users during login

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
                # Ensure there is an employees record for this user so tasks can be assigned
                emp_id = None
                try:
                    conn = get_connection()
                    c = conn.cursor()
                    c.execute("SELECT id FROM employees WHERE name = ?", (user[1],))
                    exist = c.fetchone()
                    if not exist:
                        insert_employee(user[1], 'Empleado', 0)
                        # re-query to get id
                        c.execute("SELECT id FROM employees WHERE name = ?", (user[1],))
                        exist = c.fetchone()
                    if exist:
                        emp_id = exist[0]
                    conn.close()
                except Exception:
                    try:
                        conn.close()
                    except Exception:
                        pass
                # store employee_id in session for ownership checks
                session['user']['employee_id'] = emp_id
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
    # Only pass tasks assigned to this logged-in employee (by employee_id)
    all_tasks = list_tasks_detailed()
    my_emp_id = session['user'].get('employee_id')
    tasks = [t for t in all_tasks if t.get('employee_id') is not None and my_emp_id is not None and int(t.get('employee_id')) == int(my_emp_id)]
    return render_template("dashboard_employee.html", user=session["user"], tasks=tasks)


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

    # parse JSON or form
    j = None
    try:
        j = flask_request.get_json(silent=True)
    except Exception:
        j = None

    title = flask_request.form.get('title') or (j and j.get('title'))
    description = flask_request.form.get('description') or (j and j.get('description'))
    # tests send vencimiento key for due date
    due_date = flask_request.form.get('vencimiento') or (j and j.get('vencimiento')) or flask_request.form.get('due_date') or (j and j.get('due_date'))
    employee_id = flask_request.form.get('employee_id') or (j and j.get('employee_id'))
    client_id = flask_request.form.get('client_id') or (j and j.get('client_id'))

    # CSRF check
    token = flask_request.form.get('csrf_token') or (j and j.get('csrf_token'))
    if session.get('csrf_token') != token:
        return ("Invalid CSRF", 403)

    if not title:
        return ("Missing title", 400)

    # transactional deduplication to avoid duplicates under race
    conn = get_connection()
    c = conn.cursor()
    try:
        c.execute('BEGIN IMMEDIATE')
        c.execute("""
            SELECT id FROM tasks WHERE title = ?
            AND (employee_id = ? OR (employee_id IS NULL AND ? IS NULL))
            AND (client_id = ? OR (client_id IS NULL AND ? IS NULL))
            AND (due_date = ? OR (due_date IS NULL AND ? IS NULL))
            AND (status IS NULL OR status != 'finished')
            LIMIT 1
        """, (
            title,
            int(employee_id) if employee_id else None, int(employee_id) if employee_id else None,
            int(client_id) if client_id else None, int(client_id) if client_id else None,
            due_date if due_date else None, due_date if due_date else None
        ))
        existing = c.fetchone()
        if existing:
            conn.commit()
            conn.close()
            if flask_request.headers.get('X-Requested-With') == 'XMLHttpRequest' or flask_request.is_json:
                return jsonify({'status': 'duplicate', 'id': existing[0]}), 409
            return redirect(url_for('dashboard_admin'))

        created_at = datetime.datetime.now(datetime.timezone.utc).isoformat()
        c.execute(
            "INSERT INTO tasks (title, description, employee_id, client_id, due_date, status, effective_seconds, gun_seconds, created_at) VALUES (?, ?, ?, ?, ?, 'pending', 0, 0, ?)",
            (title, description, int(employee_id) if employee_id else None, int(client_id) if client_id else None, due_date if due_date else None, created_at)
        )
        task_id = c.lastrowid
        conn.commit()
        conn.close()
    except Exception:
        try:
            conn.rollback()
        except Exception:
            pass
        try:
            conn.close()
        except Exception:
            pass
        # best-effort fallback
        create_task(title, description, int(employee_id) if employee_id else None, int(client_id) if client_id else None, due_date)
        if flask_request.headers.get('X-Requested-With') == 'XMLHttpRequest' or flask_request.is_json:
            return jsonify({'status':'created'})
        return redirect(url_for('dashboard_admin'))

    if flask_request.headers.get('X-Requested-With') == 'XMLHttpRequest' or flask_request.is_json:
        return jsonify({'status':'created','id': task_id})
    return redirect(url_for('dashboard_admin'))


# Start a task (set status running and start_time)
@app.route('/start/<int:task_id>', methods=['POST'])
def start(task_id):
    if 'user' not in session:
        return ("Forbidden", 403)
    # allow if admin, or if empleado and owns the task
    user = session['user']
    if user.get('role') != 'admin':
        # verify ownership by comparing employee_id on the task with session value
        conn = get_connection()
        c = conn.cursor()
        c.execute("SELECT employee_id FROM tasks WHERE id = ?", (task_id,))
        row = c.fetchone()
        conn.close()
        if not row:
            return ("Not found", 404)
        task_emp_id = row[0]
        session_emp_id = session['user'].get('employee_id')
        if task_emp_id is None or session_emp_id is None or int(task_emp_id) != int(session_emp_id):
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
    now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()
    # clear pause_time and set start_time
    update_task_field(task_id, 'start_time', now_iso)
    update_task_field(task_id, 'pause_time', None)
    update_task_field(task_id, 'status', 'running')
    if flask_request.headers.get('X-Requested-With') == 'XMLHttpRequest' or flask_request.is_json:
        # render actions HTML for this task so frontend can replace cell in-place
        t = get_task(task_id)
        task_dict = list_tasks_detailed()
        task_obj = next((x for x in task_dict if x['id'] == task_id), None)
        action_html = render_template('_render_actions.html', task=task_obj)
        return jsonify({'status':'running','id':task_id, 'action_html': action_html, 'total_time_fmt': task_obj.get('total_time_fmt'), 'effective_time_fmt': task_obj.get('effective_time_fmt'), 'gun_time_fmt': task_obj.get('gun_time_fmt'), 'state': task_obj.get('state')})
    return redirect(url_for('dashboard_admin'))


@app.route('/pause/<int:task_id>', methods=['POST'])
def pause(task_id):
    if 'user' not in session:
        return ("Forbidden", 403)
    user = session['user']
    if user.get('role') != 'admin':
        conn = get_connection()
        c = conn.cursor()
        c.execute("SELECT employee_id FROM tasks WHERE id = ?", (task_id,))
        row = c.fetchone()
        conn.close()
        if not row:
            return ("Not found", 404)
        task_emp_id = row[0]
        session_emp_id = session['user'].get('employee_id')
        if task_emp_id is None or session_emp_id is None or int(task_emp_id) != int(session_emp_id):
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
    # accumulate running time into effective_seconds and clear start_time
    c.execute("SELECT start_time, effective_seconds, gun_seconds FROM tasks WHERE id = ?", (task_id,))
    row = c.fetchone()
    if row:
        start_time, eff_sec, gun_sec = row
        eff_sec = eff_sec or 0
        gun_sec = gun_sec or 0
        if start_time:
            try:
                st = datetime.datetime.fromisoformat(start_time)
                diff = int((datetime.datetime.now(datetime.timezone.utc) - st).total_seconds())
                eff_sec += diff
            except Exception:
                pass
        # set pause_time now so we can track live paused seconds for gun if needed
        now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()
        c.execute("UPDATE tasks SET effective_seconds = ?, start_time = NULL, pause_time = ?, status = 'paused' WHERE id = ?",
                  (eff_sec, now_iso, task_id))
        conn.commit()
    conn.close()
    if flask_request.headers.get('X-Requested-With') == 'XMLHttpRequest' or flask_request.is_json:
        task_dict = list_tasks_detailed()
        task_obj = next((x for x in task_dict if x['id'] == task_id), None)
        action_html = render_template('_render_actions.html', task=task_obj)
        return jsonify({'status':'paused','id':task_id, 'action_html': action_html, 'total_time_fmt': task_obj.get('total_time_fmt'), 'effective_time_fmt': task_obj.get('effective_time_fmt'), 'gun_time_fmt': task_obj.get('gun_time_fmt'), 'state': task_obj.get('state')})
    return redirect(url_for('dashboard_admin'))


@app.route('/resume/<int:task_id>', methods=['POST'])
def resume(task_id):
    if 'user' not in session:
        return ("Forbidden", 403)
    user = session['user']
    if user.get('role') != 'admin':
        conn = get_connection()
        c = conn.cursor()
        c.execute("SELECT employee_id FROM tasks WHERE id = ?", (task_id,))
        row = c.fetchone()
        conn.close()
        if not row:
            return ("Not found", 404)
        task_emp_id = row[0]
        session_emp_id = session['user'].get('employee_id')
        if task_emp_id is None or session_emp_id is None or int(task_emp_id) != int(session_emp_id):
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
    now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()
    # when resuming, if there was a pause_time, accumulate paused interval into gun_seconds
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT pause_time, gun_seconds FROM tasks WHERE id = ?", (task_id,))
    row = c.fetchone()
    if row:
        pause_time, gun_sec = row
        gun_sec = gun_sec or 0
        if pause_time:
            try:
                pt = datetime.datetime.fromisoformat(pause_time)
                diff = int((datetime.datetime.now(datetime.timezone.utc) - pt).total_seconds())
                gun_sec += diff
            except Exception:
                pass
    # clear pause_time and set start_time
    update_task_field(task_id, 'pause_time', None)
    update_task_field(task_id, 'start_time', now_iso)
    update_task_field(task_id, 'gun_seconds', gun_sec)
    update_task_field(task_id, 'status', 'running')
    if flask_request.headers.get('X-Requested-With') == 'XMLHttpRequest' or flask_request.is_json:
        task_dict = list_tasks_detailed()
        task_obj = next((x for x in task_dict if x['id'] == task_id), None)
        action_html = render_template('_render_actions.html', task=task_obj)
        return jsonify({'status':'running','id':task_id, 'action_html': action_html, 'total_time_fmt': task_obj.get('total_time_fmt'), 'effective_time_fmt': task_obj.get('effective_time_fmt'), 'gun_time_fmt': task_obj.get('gun_time_fmt'), 'state': task_obj.get('state')})
    return redirect(url_for('dashboard_admin'))


@app.route('/finish/<int:task_id>', methods=['POST'])
def finish(task_id):
    if 'user' not in session:
        return ("Forbidden", 403)
    user = session['user']
    if user.get('role') != 'admin':
        conn = get_connection()
        c = conn.cursor()
        c.execute("SELECT employee_id FROM tasks WHERE id = ?", (task_id,))
        row = c.fetchone()
        conn.close()
        if not row:
            return ("Not found", 404)
        task_emp_id = row[0]
        session_emp_id = session['user'].get('employee_id')
        if task_emp_id is None or session_emp_id is None or int(task_emp_id) != int(session_emp_id):
            return ("Forbidden", 403)
    # CSRF check
    j = None
    try:
        j = flask_request.get_json(silent=True)
    except Exception:
        j = None
    token = flask_request.form.get('csrf_token') or (j and j.get('csrf_token'))
    if session.get('csrf_token') != token:
        return ("Invalid CSRF", 403)

    # accumulate running time into effective_seconds and finalize
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT start_time, effective_seconds, gun_seconds FROM tasks WHERE id = ?", (task_id,))
    row = c.fetchone()
    if row:
        start_time, eff_sec, gun_sec = row
        eff_sec = eff_sec or 0
        gun_sec = gun_sec or 0
        if start_time:
            try:
                st = datetime.datetime.fromisoformat(start_time)
                diff = int((datetime.datetime.now(datetime.timezone.utc) - st).total_seconds())
                eff_sec += diff
            except Exception:
                pass
        # finalize: clear start_time, set end_time, set status finished
        c.execute("UPDATE tasks SET effective_seconds = ?, start_time = NULL, end_time = ?, status = 'finished' WHERE id = ?",
                  (eff_sec, datetime.datetime.now(datetime.timezone.utc).isoformat(), task_id))
        conn.commit()
    conn.close()

    if flask_request.headers.get('X-Requested-With') == 'XMLHttpRequest' or flask_request.is_json:
        task_dict = list_tasks_detailed()
        task_obj = next((x for x in task_dict if x['id'] == task_id), None)
        action_html = render_template('_render_actions.html', task=task_obj)
        return jsonify({'status':'finished','id':task_id, 'action_html': action_html, 'total_time_fmt': task_obj.get('total_time_fmt'), 'effective_time_fmt': task_obj.get('effective_time_fmt'), 'gun_time_fmt': task_obj.get('gun_time_fmt'), 'state': task_obj.get('state')})
    return redirect(url_for('dashboard_admin'))
@app.route('/admin/create_employee', methods=['POST'])
def admin_create_employee():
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
    # extract fields from form or json
    name = flask_request.form.get('name') or (j and j.get('name'))
    position = flask_request.form.get('position') or (j and j.get('position'))
    salary = flask_request.form.get('salary') or (j and j.get('salary'))
    id_number = flask_request.form.get('id_number') or (j and j.get('id_number'))
    email = flask_request.form.get('email') or (j and j.get('email'))
    create_user = (flask_request.form.get('create_user') or (j and j.get('create_user')))
    user_email = flask_request.form.get('email') or (j and j.get('email'))
    user_password = flask_request.form.get('password') or (j and j.get('password'))
    user_role = flask_request.form.get('role') or (j and j.get('role'))
    if not name:
        return ("Missing name", 400)
    # call insert_employee with new optional fields
    try:
        # try to insert with id_number and email if present
        conn = get_connection()
        c = conn.cursor()
        c.execute("INSERT INTO employees (name, position, salary, id_number, email) VALUES (?, ?, ?, ?, ?)",
                  (name, position or 'Empleado', float(salary or 0), id_number, email))
        conn.commit()
        conn.close()
    except Exception:
        insert_employee(name, position or 'Empleado', float(salary or 0))
    # optionally create a user account tied by name/email
    if create_user and user_email and user_password and user_role:
        try:
            hashed = generate_password_hash(user_password)
            new_uid = insert_user(name, user_email, hashed, user_role)
            # if the created user is an empleado, also create linked employee row
            if user_role == 'empleado':
                try:
                    insert_employee(name, 'Empleado', 0, None, user_email, new_uid)
                except Exception:
                    pass
        except Exception:
            pass
    return redirect(url_for('dashboard_admin'))

@app.route('/admin/create_client', methods=['POST'])
def admin_create_client():
    # this endpoint is now handled by create_user flow; keep for compatibility but redirect
    return redirect(url_for('dashboard_admin'))
    


@app.route('/assign/<int:task_id>', methods=['POST'])
def assign(task_id):
    # endpoint removed: assignments should be done via admin create/edit UI
    return ("Not available", 404)


@app.route('/admin/create_user', methods=['POST'])
def admin_create_user():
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
    name = flask_request.form.get('name') or (j and j.get('name'))
    id_number = flask_request.form.get('id_number') or (j and j.get('id_number'))
    email = flask_request.form.get('email') or (j and j.get('email'))
    password = flask_request.form.get('password') or (j and j.get('password'))
    role = flask_request.form.get('role') or (j and j.get('role'))
    if not (name and id_number and email and password and role):
        return ("Missing fields", 400)
    try:
        hashed = generate_password_hash(password)
        new_uid = insert_user(name, email, hashed, role)
        if role == 'empleado':
            try:
                insert_employee(name, 'Empleado', 0, id_number, email, new_uid)
            except Exception:
                pass
    except Exception:
        pass
    return redirect(url_for('dashboard_admin'))


@app.route('/update_due/<int:task_id>', methods=['POST'])
def update_due(task_id):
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
    due = None
    if j:
        due = j.get('due_date')
    else:
        due = request.form.get('due_date')
    update_task_field(task_id, 'due_date', due)
    return jsonify({'id': task_id, 'due_date': due})


@app.route('/tasks')
def tasks_api():
    tasks = list_tasks_detailed()
    return jsonify(tasks)


def sse_stream(interval=2):
    import time, json
    while True:
        try:
            tasks = list_tasks_detailed()
            payload = json.dumps(tasks)
            # SSE format: data: <payload>\n\n
            yield f"data: {payload}\n\n"
        except Exception:
            # emit empty ping to keep connection alive
            yield "data: []\n\n"
        time.sleep(interval)


@app.route('/stream')
def stream():
    # Server-Sent Events endpoint
    return Response(sse_stream(), mimetype='text/event-stream')


@app.route('/export')
def export():
    # only admin can export
    if 'user' not in session or session['user'].get('role') != 'admin':
        return ("Forbidden", 403)
    # export tasks to excel using pandas
    tasks = list_tasks_detailed()
    # build dataframe with the same columns shown in the UI
    df = pd.DataFrame([{
        'ID': t['id'],
        'Title': t['title'],
        'Vencimiento': t.get('due_date') or '',
        'Employee': t['employee'] or '',
        'Client': t['client'] or '',
        'State': t['state'],
        'Total': t['total_time_fmt'],
        'Effective': t['effective_time_fmt'],
        'GUN': t['gun_time_fmt']
    } for t in tasks])

    buf = io.BytesIO()
    # Use xlsxwriter to apply cell formats (colors) per state
    with pd.ExcelWriter(buf, engine='xlsxwriter') as writer:
        df.to_excel(writer, index=False, sheet_name='tasks')
        workbook = writer.book
        worksheet = writer.sheets['tasks']

        # define colors matching the UI row states
        fmt_pending = workbook.add_format({'bg_color': '#f0f0f0'})
        fmt_running = workbook.add_format({'bg_color': '#e6ffed'})
        fmt_paused = workbook.add_format({'bg_color': '#e8f4ff'})
        fmt_finished = workbook.add_format({'bg_color': '#dff7e6'})

        # map states to formats
        state_to_fmt = {
            'pending': fmt_pending,
            'running': fmt_running,
            'paused': fmt_paused,
            'finished': fmt_finished
        }

        # iterate rows and apply format based on State column (which is column F / index 5)
        for row_idx, t in enumerate(tasks, start=1):
            state = t.get('state')
            fmt = state_to_fmt.get(state)
            if fmt:
                # apply formatting to the whole row range (A..I)
                worksheet.set_row(row_idx, cell_format=fmt)

        # set some column widths for readability
        worksheet.set_column('A:A', 6)
        worksheet.set_column('B:B', 20)
        worksheet.set_column('C:C', 12)
        worksheet.set_column('D:D', 18)
        worksheet.set_column('E:E', 18)
        worksheet.set_column('F:F', 12)
        worksheet.set_column('G:I', 12)

    buf.seek(0)
    return send_file(buf, download_name='tasks.xlsx', as_attachment=True, mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')


if __name__ == "__main__":
    app.run(debug=True)
