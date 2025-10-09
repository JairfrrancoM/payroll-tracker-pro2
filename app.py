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
from flask import Response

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
    # support both form-encoded and JSON body (AJAX) submissions
    title = (request.form.get('title') or (j and j.get('title')))
    employee_id = (request.form.get('employee_id') or (j and j.get('employee_id')))
    client_id = (request.form.get('client_id') or (j and j.get('client_id')))
    description = (request.form.get('description') or (j and j.get('description')) or '')
    due_date = (request.form.get('vencimiento') or request.form.get('due_date') or (j and (j.get('vencimiento') or j.get('due_date'))))

    # validations: title, employee and vencimiento required server-side
    missing = []
    if not title:
        missing.append('title')
    if not employee_id:
        missing.append('employee_id')
    if not client_id:
        missing.append('client_id')
    if not due_date:
        missing.append('vencimiento')

    # If any missing, for AJAX return JSON error, otherwise re-render dashboard with an inline message
    if missing:
        # map keys to user-friendly labels
        label_map = {
            'title': 'Título',
            'employee_id': 'Empleado',
            'client_id': 'Cliente',
            'vencimiento': 'Vencimiento'
        }
        missing_labels = [label_map.get(k, k) for k in missing]
        if flask_request.headers.get('X-Requested-With') == 'XMLHttpRequest' or flask_request.is_json:
            return jsonify({'error': 'Missing required fields', 'missing_keys': missing, 'missing_labels': missing_labels}), 400
        # prepare context to re-render dashboard with error and preserve submitted values
        conn = get_connection()
        c = conn.cursor()
        c.execute("SELECT id, name FROM employees")
        employees = c.fetchall()
        c.execute("SELECT id, name FROM clients")
        clients = c.fetchall()
        conn.close()
        tasks = list_tasks_detailed()
        form = {
            'title': title or '',
            'employee_id': employee_id or '',
            'client_id': client_id or '',
            'vencimiento': due_date or '',
            'description': description or ''
        }
        error_msg = 'Por favor complete los campos: ' + ', '.join(missing_labels)
        return render_template('dashboard_admin.html', user=session['user'], tasks=tasks, employees=employees, clients=clients, form_error=error_msg, form=form)

    # all required present -> perform transactional deduplication to avoid duplicates
    import datetime
    conn = get_connection()
    c = conn.cursor()
    try:
        # lock the DB for this transaction to avoid race conditions
        c.execute('BEGIN IMMEDIATE')
        # check for any existing non-finished task with same identifying fields
        c.execute("""
            SELECT id FROM tasks WHERE title = ?
            AND (employee_id = ? OR (employee_id IS NULL AND ? IS NULL))
            AND (client_id = ? OR (client_id IS NULL AND ? IS NULL))
            AND (due_date = ? OR (due_date IS NULL AND ? IS NULL))
            AND (status IS NULL OR status != 'finished')
            LIMIT 1
        """, (
            title,
            employee_id if employee_id else None, employee_id if employee_id else None,
            client_id if client_id else None, client_id if client_id else None,
            due_date if due_date else None, due_date if due_date else None
        ))
        existing = c.fetchone()
        if existing:
            # already exists
            conn.commit()
            conn.close()
            if flask_request.headers.get('X-Requested-With') == 'XMLHttpRequest' or flask_request.is_json:
                return jsonify({'status': 'duplicate', 'id': existing[0]}), 409
            return redirect(url_for('dashboard_admin'))

        # insert new task here in the same transaction
        created_at = datetime.datetime.now(datetime.timezone.utc).isoformat()
        c.execute(
            "INSERT INTO tasks (title, description, employee_id, client_id, due_date, status, effective_seconds, gun_seconds, created_at) VALUES (?, ?, ?, ?, ?, 'pending', 0, 0, ?)",
            (title, description, employee_id if employee_id else None, client_id if client_id else None, due_date if due_date else None, created_at)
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
        # fallback to create_task (best-effort)
        create_task(title, description, employee_id if employee_id else None, client_id if client_id else None, due_date)
        if flask_request.headers.get('X-Requested-With') == 'XMLHttpRequest' or flask_request.is_json:
            return jsonify({'status':'created'})
        return redirect(url_for('dashboard_admin'))

    if flask_request.headers.get('X-Requested-With') == 'XMLHttpRequest' or flask_request.is_json:
        return jsonify({'status':'created','id': task_id})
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
    # if running, accumulate running time into effective_seconds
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
