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
            salary REAL NOT NULL
        )
    """)

    # Tabla de clientes
    c.execute("""
        CREATE TABLE IF NOT EXISTS clients (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT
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

    # Ensure columns for migrations: accumulated_seconds and last_change
    try:
        c.execute("PRAGMA table_info(tasks)")
        cols = [r[1] for r in c.fetchall()]
        if 'accumulated_seconds' not in cols:
            c.execute("ALTER TABLE tasks ADD COLUMN accumulated_seconds INTEGER DEFAULT 0")
        if 'last_change' not in cols:
            c.execute("ALTER TABLE tasks ADD COLUMN last_change TEXT")
        conn.commit()
    except Exception:
        # if tasks doesn't exist yet or other issue, ignore — table was just created above
        pass

    conn.close()


def insert_user(name, email, password, role):
    conn = get_connection()
    c = conn.cursor()
    c.execute("INSERT INTO users (name, email, password, role) VALUES (?, ?, ?, ?)",
              (name, email, password, role))
    conn.commit()
    conn.close()


def insert_employee(name, position, salary):
    conn = get_connection()
    c = conn.cursor()
    c.execute("INSERT INTO employees (name, position, salary) VALUES (?, ?, ?)",
              (name, position, salary))
    conn.commit()
    conn.close()


def insert_client(name, email):
    conn = get_connection()
    c = conn.cursor()
    c.execute("INSERT INTO clients (name, email) VALUES (?, ?)", (name, email))
    conn.commit()
    conn.close()


def create_task(title, description, employee_id, client_id):
    conn = get_connection()
    c = conn.cursor()
    c.execute("INSERT INTO tasks (title, description, employee_id, client_id, status) VALUES (?, ?, ?, ?, 'pending')",
              (title, description, employee_id or None, client_id or None))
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
    conn = get_connection()
    c = conn.cursor()
    c.execute("""
        SELECT t.id, t.title, t.description, t.status, t.start_time, t.end_time, t.accumulated_seconds,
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
        tid, title, desc, status, start_time, end_time, acc_sec, emp, cli = r
        total = acc_sec or 0
        # if running, add (now - start_time)
        if status == 'running' and start_time:
            try:
                st = datetime.datetime.fromisoformat(start_time)
                total += int((datetime.datetime.utcnow() - st).total_seconds())
            except Exception:
                pass

        def fmt(s):
            h = s // 3600
            m = (s % 3600) // 60
            sec = s % 60
            return f"{h:02d}:{m:02d}:{sec:02d}"

        out.append({
            'id': tid,
            'title': title,
            'description': desc,
            'state': status,
            'employee': emp,
            'client': cli,
            'total_seconds': total,
            'total_time_fmt': fmt(total)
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
