from database import init_db, insert_user, insert_employee, insert_client, get_user_by_email, get_connection
from werkzeug.security import generate_password_hash

# Inicializa la base de datos
init_db()
print("✅ Base de datos inicializada.")

# Inserta usuarios base
users = [
    ("Mateo", "mateo@empresa.com", "123456", "admin"),
    ("Sebastian", "sebastian@empresa.com", "123456", "admin"),
    ("Jair", "jairfrranco@gmail.com", "123456", "admin"),
    ("Gestor", "gestor@empresa.com", "123456", "admin"),
    ("Prueba", "prueba@empresa.com", "123456", "empleado"),
]

for name, email, password, role in users:
    # avoid duplicates if the user with same email already exists
    hashed = generate_password_hash(password)
    try:
        existing = get_user_by_email(email)
        if not existing:
            insert_user(name, email, hashed, role)
    except Exception:
        try:
            insert_user(name, email, hashed, role)
        except Exception:
            pass

print("✅ Usuarios creados con éxito.")

# Inserta empleados de ejemplo
employees = [
    ("Juan Pérez", "Desarrollador", 2500000),
    ("Ana Gómez", "Diseñadora", 2300000),
    ("Prueba", "Empleado", 0),
]

for name, position, salary in employees:
    # avoid duplicate employees by name
    try:
        conn = get_connection()
        c = conn.cursor()
        c.execute("SELECT id FROM employees WHERE name = ?", (name,))
        if not c.fetchone():
            insert_employee(name, position, salary)
        conn.close()
    except Exception:
        try:
            conn.close()
        except Exception:
            pass

print("✅ Empleados insertados.")

# Inserta clientes de ejemplo
clients = [
    ("Cliente A", "clientea@correo.com"),
    ("Cliente B", "clienteb@correo.com"),
]

for name, email in clients:
    # avoid duplicate clients by name
    try:
        conn = get_connection()
        c = conn.cursor()
        c.execute("SELECT id FROM clients WHERE name = ?", (name,))
        if not c.fetchone():
            insert_client(name, email)
        conn.close()
    except Exception:
        try:
            conn.close()
        except Exception:
            pass

print("✅ Clientes insertados.")
print("🎉 Base de datos inicializada con usuarios, empleados y clientes.")
