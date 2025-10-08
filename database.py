import sqlite3
from werkzeug.security import generate_password_hash
from datetime import datetime

DB = "payroll_tracker.db"

def get_connection():
    conn = sqlite3.connect(DB, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_connection()
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS employees (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL
    )''')
    c.execute('''CREATE TABLE IF NOT EXISTS clients (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL
    )''')
    c.execute('''CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT,
        email TEXT UNIQUE,
        password TEXT,
        role TEXT
    )''')
    c.execute('''CREATE TABLE IF NOT EXISTS tasks (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        employee_id INTEGER,
        client_id INTEGER,
        title TEXT,
        description TEXT,
        state TEXT DEFAULT 'pending',
        start_time TEXT,
        end_time TEXT,
        total_time REAL DEFAULT 0,
        gun_time REAL DEFAULT 0,
        net_time REAL DEFAULT 0,
        FOREIGN KEY(employee_id) REFERENCES employees(id),
        FOREIGN KEY(client_id) REFERENCES clients(id)
    )''')
    conn.commit()
    conn.close()

def insert_employee(name):
    conn = get_connection()
    c = conn.cursor()
    c.execute("INSERT INTO employees (name) VALUES (?)", (name,))
    conn.commit()
    conn.close()

def insert_client(name):
    conn = get_connection()
    c = conn.cursor()
    c.execute("INSERT INTO clients (name) VALUES (?)", (name,))
    conn.commit()
    conn.close()

def insert_user(name, email, password_plain, role='employee'):
    hashed = generate_password_hash(password_plain)
    conn = get_connection()
    c = conn.cursor()
    c.execute("INSERT OR REPLACE INTO users (name,email,password,role) VALUES (?,?,?,?)",
              (name, email, hashed, role))
    conn.commit()
    conn.close()

def get_user_by_email(email):
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT id,name,email,password,role FROM users WHERE email=?", (email,))
    row = c.fetchone()
    conn.close()
    return dict(row) if row else None

def get_employees():
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT id, name FROM employees ORDER BY id")
    rows = c.fetchall()
    conn.close()
    return [dict(r) for r in rows]

def get_clients():
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT id, name FROM clients ORDER BY id")
    rows = c.fetchall()
    conn.close()
    return [dict(r) for r in rows]

def create_task(employee_id, client_id, title, description=''):
    conn = get_connection()
    c = conn.cursor()
    c.execute("INSERT INTO tasks (employee_id, client_id, title, description, state) VALUES (?,?,?,?,?)",
              (employee_id, client_id, title, description, 'pending'))
    conn.commit()
    conn.close()

def get_all_tasks():
    conn = get_connection()
    c = conn.cursor()
    c.execute("""SELECT t.*, e.name as employee, cl.name as client
                 FROM tasks t
                 LEFT JOIN employees e ON t.employee_id = e.id
                 LEFT JOIN clients cl ON t.client_id = cl.id
                 ORDER BY t.id DESC""")
    rows = c.fetchall()
    conn.close()
    tasks = []
    for r in rows:
        tasks.append({
            'id': r['id'],
            'employee_id': r['employee_id'],
            'client_id': r['client_id'],
            'title': r['title'],
            'description': r['description'],
            'state': r['state'],
            'start_time': r['start_time'],
            'end_time': r['end_time'],
            'total_time': r['total_time'] or 0,
            'gun_time': r['gun_time'] or 0,
            'net_time': r['net_time'] or 0,
            'employee': r['employee'],
            'client': r['client']
        })
    return tasks

def start_task(task_id):
    conn = get_connection()
    c = conn.cursor()
    now = datetime.utcnow().isoformat()
    c.execute("UPDATE tasks SET state='running', start_time=? WHERE id=?", (now, task_id))
    conn.commit()
    conn.close()

def pause_task(task_id):
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT start_time, gun_time FROM tasks WHERE id=?", (task_id,))
    row = c.fetchone()
    elapsed = 0
    if row and row['start_time']:
        try:
            st = datetime.fromisoformat(row['start_time'])
            elapsed = int((datetime.utcnow() - st).total_seconds())
        except Exception:
            elapsed = 0
    gun = (row['gun_time'] or 0) + elapsed if row else elapsed
    c.execute("UPDATE tasks SET state='paused', gun_time=? WHERE id=?", (gun, task_id))
    conn.commit()
    conn.close()

def resume_task(task_id):
    conn = get_connection()
    c = conn.cursor()
    now = datetime.utcnow().isoformat()
    c.execute("UPDATE tasks SET state='running', start_time=? WHERE id=?", (now, task_id))
    conn.commit()
    conn.close()

def finish_task(task_id):
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT start_time, gun_time FROM tasks WHERE id=?", (task_id,))
    row = c.fetchone()
    total = 0
    gun = row['gun_time'] or 0 if row else 0
    if row and row['start_time']:
        try:
            st = datetime.fromisoformat(row['start_time'])
            total = (datetime.utcnow() - st).total_seconds()
        except Exception:
            total = 0
    net = total - gun
    now = datetime.utcnow().isoformat()
    c.execute("UPDATE tasks SET state='finished', end_time=?, total_time=?, net_time=?, gun_time=? WHERE id=?",
              (now, total, net, gun, task_id))
    conn.commit()
    conn.close()
