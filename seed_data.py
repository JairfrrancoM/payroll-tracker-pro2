from database import init_db, insert_user, insert_employee, insert_client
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
    hashed = generate_password_hash(password)
    insert_user(name, email, hashed, role)

print("✅ Usuarios creados con éxito.")

# Inserta empleados de ejemplo
employees = [
    ("Juan Pérez", "Desarrollador", 2500000),
    ("Ana Gómez", "Diseñadora", 2300000),
]

for name, position, salary in employees:
    insert_employee(name, position, salary)

print("✅ Empleados insertados.")

# Inserta clientes de ejemplo
clients = [
    ("Cliente A", "clientea@correo.com"),
    ("Cliente B", "clienteb@correo.com"),
]

for name, email in clients:
    insert_client(name, email)

print("✅ Clientes insertados.")
print("🎉 Base de datos inicializada con usuarios, empleados y clientes.")
