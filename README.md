# Payroll Tracker Pro (mini)

Pequeña app Flask para gestionar tareas y control de tiempos.

Requisitos
- Python 3.10+
- Dependencias en `requirements.txt` (Flask, pandas, openpyxl, xlsxwriter)

Instalación y uso

1. Crear un entorno virtual e instalar dependencias:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

2. Inicializar la base de datos (esto crea `payroll_tracker.db`):

```bash
python3 seed_data.py
```

3. Ejecutar la app:

```bash
python3 app.py
```

4. Credenciales de ejemplo (desde `seed_data.py`):
- `mateo@empresa.com` / `123456` (admin)

Pruebas

```bash
pip install pytest
pytest -q
```

Notas
- Endpoints de control de tareas (`/create`, `/start/<id>`, `/pause/<id>`, `/resume/<id>`, `/finish/<id>`) están restringidos a usuarios con rol `admin`.
- `export` genera un Excel con las tareas.
