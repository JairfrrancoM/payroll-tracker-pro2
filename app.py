from flask import Flask, render_template, request, redirect, url_for, session, jsonify, send_file
from database import (get_user_by_email, create_task, get_all_tasks, get_employees, get_clients,
                      start_task, pause_task, resume_task, finish_task, get_employee_email)
from email_utils import send_task_assigned_email
from datetime import timedelta, datetime
import pandas as pd
import io
import functools

app = Flask(__name__)
app.secret_key = 'supersecretkey'

def login_required(view):
    @functools.wraps(view)
    def wrapped(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        return view(*args, **kwargs)
    return wrapped

@app.route('/login', methods=['GET','POST'])
def login():
    error = None
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        user = get_user_by_email(email)
        if user:
            from werkzeug.security import check_password_hash
            if check_password_hash(user['password'], password):
                session['user_id'] = user['id']
                session['user_name'] = user['name']
                session['user_role'] = user['role']
                return redirect(url_for('index'))
        error = 'Credenciales incorrectas'
    return render_template('login.html', error=error)

@app.route('/logout')
@login_required
def logout():
    session.clear()
    return redirect(url_for('login'))

def format_hhmmss(seconds):
    if seconds is None:
        return '00:00:00'
    seconds = int(round(seconds))
    return str(timedelta(seconds=seconds))

@app.route('/')
@login_required
def index():
    employees = get_employees()
    clients = get_clients()
    tasks = get_all_tasks()
    for t in tasks:
        t['total_time_fmt'] = format_hhmmss(t['total_time'])
        t['gun_time_fmt'] = format_hhmmss(t['gun_time'])
        t['net_time_fmt'] = format_hhmmss(t['net_time'])
    if session.get('user_role') != 'admin':
        user_name = session.get('user_name')
        emp = next((e for e in employees if e['name']==user_name), None)
        if emp:
            tasks = [t for t in tasks if t['employee_id']==emp['id']]
    return render_template('index.html', employees=employees, clients=clients, tasks=tasks,
                           user={'name':session.get('user_name'),'role':session.get('user_role')})

@app.route('/tasks')
@login_required
def tasks_json():
    tasks = get_all_tasks()
    for t in tasks:
        t['total_time_fmt'] = format_hhmmss(t['total_time'])
        t['gun_time_fmt'] = format_hhmmss(t['gun_time'])
        t['net_time_fmt'] = format_hhmmss(t['net_time'])
    if session.get('user_role') != 'admin':
        employees = get_employees()
        user_name = session.get('user_name')
        emp = next((e for e in employees if e['name']==user_name), None)
        if emp:
            tasks = [t for t in tasks if t['employee_id']==emp['id']]
    return jsonify(tasks)

@app.route('/create', methods=['POST'])
@login_required
def create():
    if session.get('user_role') != 'admin':
        return 'No autorizado', 403
    employee_id = int(request.form.get('employee_id'))
    client_id = int(request.form.get('client_id'))
    title = request.form.get('title')
    description = request.form.get('description','')
    create_task(employee_id, client_id, title, description)
    to_email = get_employee_email(employee_id)
    # Do not send if target is jair@example.com
    if to_email and to_email != 'jair@example.com':
        send_task_assigned_email(to_email, title)
    return redirect(url_for('index'))

@app.route('/start/<int:task_id>', methods=['POST'])
@login_required
def start(task_id):
    start_task(task_id)
    return redirect(url_for('index'))

@app.route('/pause/<int:task_id>', methods=['POST'])
@login_required
def pause(task_id):
    pause_task(task_id)
    return redirect(url_for('index'))

@app.route('/resume/<int:task_id>', methods=['POST'])
@login_required
def resume(task_id):
    resume_task(task_id)
    return redirect(url_for('index'))

@app.route('/finish/<int:task_id>', methods=['POST'])
@login_required
def finish(task_id):
    finish_task(task_id)
    return redirect(url_for('index'))

@app.route('/export')
@login_required
def export():
    if session.get('user_role') != 'admin':
        return 'No autorizado', 403
    tasks = get_all_tasks()
    df = pd.DataFrame([{
        'ID': t['id'],
        'Empleado': t['employee'],
        'Cliente': t['client'],
        'Título': t['title'],
        'Descripción': t['description'],
        'Estado': t['state'],
        'Inicio': t['start_time'],
        'Fin': t['end_time'],
        'Tiempo Total (s)': int(round(t['total_time'])),
        'Tiempo GUN (s)': int(round(t['gun_time'])),
        'Tiempo Neto (s)': int(round(t['net_time']))
    } for t in tasks])
    def fm(s): return str(timedelta(seconds=int(s))) if s is not None else '00:00:00'
    df['Tiempo Total'] = df['Tiempo Total (s)'].apply(fm)
    df['Tiempo GUN'] = df['Tiempo GUN (s)'].apply(fm)
    df['Tiempo Neto'] = df['Tiempo Neto (s)'].apply(fm)
    resumen = df.groupby(['Empleado','Cliente']).agg({'Tiempo Total (s)':'sum','Tiempo GUN (s)':'sum','ID':'count'}).reset_index().rename(columns={'ID':'Tareas'})
    resumen['Tiempo Total'] = resumen['Tiempo Total (s)'].apply(fm)
    resumen['Tiempo GUN'] = resumen['Tiempo GUN (s)'].apply(fm)
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine='xlsxwriter') as writer:
        df.to_excel(writer, sheet_name='Detalle', index=False)
        resumen.to_excel(writer, sheet_name='Resumen', index=False)
    output.seek(0)
    filename = f"reporte_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.xlsx"
    return send_file(output, download_name=filename, as_attachment=True, mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=8080, debug=True)
