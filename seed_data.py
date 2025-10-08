from database import init_db, insert_employee, insert_client, insert_user

# Inicializar DB y datos de prueba
init_db()

# Empleados
for name in ['Mateo', 'Sebastian', 'Jair']:
    insert_employee(name)

# Clientes
for name in ['WAWANDCO', 'PAYNEXT', 'CS3 SAS']:
    insert_client(name)

# Usuarios (admins + employees)
insert_user(name='GESTOR', email='jairfrranco@gmail.com', password_plain='123456', role='admin')
insert_user(name='Jair', email='jair@example.com', password_plain='123456', role='admin')
insert_user(name='Admin', email='admin@example.com', password_plain='123456', role='admin')
insert_user(name='Mateo', email='mateo@example.com', password_plain='123456', role='employee')
insert_user(name='Sebastian', email='sebastian@example.com', password_plain='123456', role='employee')

print('✅ Base de datos inicializada con empleados, clientes y usuarios de prueba.')
