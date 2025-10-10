import sqlite3

DB_NAME = "payroll_tracker.db"


def get_connection():
    return sqlite3.connect(DB_NAME)


def init_db():
    conn = get_connection()
    c = conn.cursor()

    # Tabla de usuarios
    c.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            role TEXT NOT NULL
        )
    """)

    # Tabla de empleados
    c.execute("""
        CREATE TABLE IF NOT EXISTS employees (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            position TEXT NOT NULL,
            salary REAL NOT NULL,
            id_number TEXT,
            email TEXT
        )
    """)

    # Tabla de clientes
    c.execute("""
        CREATE TABLE IF NOT EXISTS clients (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT,
            nit TEXT
        )
    """)

    # Tabla de tareas
    c.execute("""
        CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            description TEXT,
            employee_id INTEGER,
            client_id INTEGER,
            start_time TEXT,
            end_time TEXT,
            status TEXT DEFAULT 'pending',
            accumulated_seconds INTEGER DEFAULT 0,
            last_change TEXT,
            FOREIGN KEY (employee_id) REFERENCES employees(id),
            FOREIGN KEY (client_id) REFERENCES clients(id)
        )
    """)

    conn.commit()
    # Safe backup before migrations
    try:
        import shutil, time
        backup_name = f"{DB_NAME}.bak.{int(time.time())}"
        shutil.copyfile(DB_NAME, backup_name)
    except Exception:
        # ignore if DB file doesn't exist yet
        pass

    # Ensure columns for migrations: accumulated_seconds, last_change, effective_seconds, gun_seconds, pause_time, due_date
    try:
        c.execute("PRAGMA table_info(tasks)")
        cols = [r[1] for r in c.fetchall()]
        if 'accumulated_seconds' not in cols:
            c.execute("ALTER TABLE tasks ADD COLUMN accumulated_seconds INTEGER DEFAULT 0")
        if 'last_change' not in cols:
            c.execute("ALTER TABLE tasks ADD COLUMN last_change TEXT")
        if 'effective_seconds' not in cols:
            c.execute("ALTER TABLE tasks ADD COLUMN effective_seconds INTEGER DEFAULT 0")
        if 'gun_seconds' not in cols:
            c.execute("ALTER TABLE tasks ADD COLUMN gun_seconds INTEGER DEFAULT 0")
        if 'pause_time' not in cols:
            c.execute("ALTER TABLE tasks ADD COLUMN pause_time TEXT")
        if 'due_date' not in cols:
            c.execute("ALTER TABLE tasks ADD COLUMN due_date TEXT")
        if 'created_at' not in cols:
            c.execute("ALTER TABLE tasks ADD COLUMN created_at TEXT")
        conn.commit()
    except Exception:
        # if tasks doesn't exist yet or other issue, ignore — table was just created above
        pass

    conn.close()

    # Ensure there is at least one admin user and some demo employee/client for tests
    try:
        from werkzeug.security import generate_password_hash
        conn = get_connection()
        c = conn.cursor()
        # default admin Mateo
        c.execute("SELECT id FROM users WHERE email = ?", ('mateo@empresa.com',))
        if not c.fetchone():
            hashed = generate_password_hash('123456')
            c.execute("INSERT INTO users (name, email, password, role) VALUES (?, ?, ?, ?)", ('Mateo', 'mateo@empresa.com', hashed, 'admin'))
        # ensure at least one employee
        c.execute("SELECT COUNT(*) FROM employees")
        if c.fetchone()[0] == 0:
            c.execute("INSERT INTO employees (name, position, salary) VALUES (?, ?, ?)", ('Empleado Demo', 'Empleado', 0))
        # ensure at least one client
        c.execute("SELECT COUNT(*) FROM clients")
        if c.fetchone()[0] == 0:
            c.execute("INSERT INTO clients (name, email) VALUES (?, ?)", ('Cliente Demo', 'cliente@demo.com'))
        conn.commit()
        conn.close()
    except Exception:
        try:
            conn.close()
        except Exception:
            pass

    # Ensure employees table has id_number and email columns
    try:
        conn = get_connection()
        c = conn.cursor()
        c.execute("PRAGMA table_info(employees)")
        emp_cols = [r[1] for r in c.fetchall()]
        if 'id_number' not in emp_cols:
            c.execute("ALTER TABLE employees ADD COLUMN id_number TEXT")
        if 'email' not in emp_cols:
            c.execute("ALTER TABLE employees ADD COLUMN email TEXT")
        if 'user_id' not in emp_cols:
            c.execute("ALTER TABLE employees ADD COLUMN user_id INTEGER")
        c.execute("PRAGMA table_info(clients)")
        cli_cols = [r[1] for r in c.fetchall()]
        if 'nit' not in cli_cols:
            c.execute("ALTER TABLE clients ADD COLUMN nit TEXT")
        conn.commit()
        conn.close()
    except Exception:
        try:
            conn.close()
        except Exception:
            pass


def insert_user(name, email, password, role):
    conn = get_connection()
    c = conn.cursor()
    c.execute("INSERT INTO users (name, email, password, role) VALUES (?, ?, ?, ?)",
              (name, email, password, role))
    conn.commit()
    uid = c.lastrowid
    conn.close()
    return uid


def insert_employee(name, position, salary, id_number=None, email=None, user_id=None):
    conn = get_connection()
    c = conn.cursor()
    try:
        c.execute(
            "INSERT INTO employees (name, position, salary, id_number, email, user_id) VALUES (?, ?, ?, ?, ?, ?)",
            (name, position, salary, id_number, email, user_id)
        )
    except Exception:
        c.execute("INSERT INTO employees (name, position, salary) VALUES (?, ?, ?)", (name, position, salary))
    conn.commit()
    eid = c.lastrowid
    conn.close()
    return eid


def insert_client(name, email, nit=None):
    conn = get_connection()
    c = conn.cursor()
    try:
        c.execute("INSERT INTO clients (name, email, nit) VALUES (?, ?, ?)", (name, email, nit))
    except Exception:
        c.execute("INSERT INTO clients (name, email) VALUES (?, ?)", (name, email))
    conn.commit()
    conn.close()


def create_task(title, description, employee_id, client_id, due_date=None):
    conn = get_connection()
    c = conn.cursor()
    import datetime
    created_at = datetime.datetime.now(datetime.timezone.utc).isoformat()
    c.execute(
        "INSERT INTO tasks (title, description, employee_id, client_id, due_date, status, effective_seconds, gun_seconds, created_at) VALUES (?, ?, ?, ?, ?, 'pending', 0, 0, ?)",
        (title, description, employee_id or None, client_id or None, due_date or None, created_at)
    )
    conn.commit()
    task_id = c.lastrowid
    conn.close()
    return task_id


def get_task(task_id):
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT * FROM tasks WHERE id = ?", (task_id,))
    row = c.fetchone()
    conn.close()
    return row


def update_task_field(task_id, field, value):
    conn = get_connection()
    c = conn.cursor()
    c.execute(f"UPDATE tasks SET {field} = ? WHERE id = ?", (value, task_id))
    conn.commit()
    conn.close()


def list_tasks_detailed():
    """Return tasks as list of dicts with computed times and human-friendly fields"""
    import datetime
    now = datetime.datetime.now(datetime.timezone.utc)
    conn = get_connection()
    c = conn.cursor()
    c.execute("""
        SELECT t.id, t.title, t.description, t.status, t.start_time, t.end_time, t.accumulated_seconds,
               t.effective_seconds, t.gun_seconds, t.pause_time, t.due_date,
               t.employee_id, t.client_id,
               e.name AS employee, c.name AS client
        FROM tasks t
        LEFT JOIN employees e ON t.employee_id = e.id
        LEFT JOIN clients c ON t.client_id = c.id
        ORDER BY t.id DESC
    """)
    rows = c.fetchall()
    conn.close()

    out = []
    for r in rows:
        (tid, title, desc, status, start_time, end_time, acc_sec,
         eff_sec, gun_sec, pause_time, due_date, emp_id, cli_id, emp, cli) = r

        # base values
        eff = eff_sec or 0
        gun = gun_sec or 0
        total = eff + gun

        # if currently running, add live running time to effective and total
        if status == 'running' and start_time:
            try:
                st = datetime.datetime.fromisoformat(start_time)
                live = int((now - st).total_seconds())
                eff += live
                total += live
            except Exception:
                pass

        # if currently paused, add live paused time to gun and total so total doesn't stop
        if status == 'paused' and pause_time:
            try:
                pt = datetime.datetime.fromisoformat(pause_time)
                live_pause = int((now - pt).total_seconds())
                gun += live_pause
                total += live_pause
            except Exception:
                pass

        def fmt(s):
            h = s // 3600
            m = (s % 3600) // 60
            sec = s % 60
            return f"{h:02d}:{m:02d}:{sec:02d}"

        # overdue logic: mark overdue if due_date is in the past (task not finished)
        overdue = False
        days_overdue = 0
        if due_date:
            try:
                dd = datetime.datetime.fromisoformat(due_date)
                delta = now - dd
                # days_overdue is non-negative days passed since due date
                days_overdue = max(0, delta.days)
                if status != 'finished' and delta.total_seconds() > 0:
                    overdue = True
            except Exception:
                overdue = False

        out.append({
            'id': tid,
            'title': title,
            'description': desc,
            'state': status,
            'employee': emp,
            'client': cli,
            'employee_id': emp_id,
            'client_id': cli_id,
            'due_date': due_date,
            'overdue': overdue,
            'days_overdue': days_overdue,
            'total_seconds': total,
            'total_time_fmt': fmt(total),
            'effective_seconds': eff,
            'effective_time_fmt': fmt(eff),
            'gun_seconds': gun,
            'gun_time_fmt': fmt(gun)
        })

    return out


def get_user_by_email(email):
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT * FROM users WHERE email = ?", (email,))
    user = c.fetchone()
    conn.close()
    return user


def get_all_tasks():
    conn = get_connection()
    c = conn.cursor()
    c.execute("""
        SELECT t.id, t.title, t.description, t.status, e.name AS employee, c.name AS client
        FROM tasks t
        LEFT JOIN employees e ON t.employee_id = e.id
        LEFT JOIN clients c ON t.client_id = c.id
    """)
    data = c.fetchall()
    conn.close()
    return data
