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

- Actualización: se agregó un endpoint SSE (`/stream`) para actualizaciones en tiempo real desde el servidor. El cliente usa EventSource cuando está disponible; si no, el fallback hace polling cada 5 segundos (antes era 1s).

Arranque y detención (rápido)

- Ejecutar en primer plano (útil para desarrollo):

```bash
python3 app.py
```

- Ejecutar reseteando la base de datos y seed (ATENCIÓN: esto eliminará/reescribirá datos):

```bash
python3 run_all.py
```

- Ejecutar en background (nohup / disown):

```bash
nohup python3 app.py > app.log 2>&1 &
```

- Detener la app (en la terminal donde corre): presionar Ctrl+C

- Detener desde otra terminal (buscar pid y matar):

```bash
ps aux | grep app.py
kill <PID>
# o usar pkill -f 'python3 app.py'
```

Advertencia: `run_all.py` borra la base de datos actual y crea una nueva semilla. No lo ejecutes en entornos con datos importantes.

✅ OPCIÓN 1 — Cerrar el proceso anterior (recomendado)

Ejecuta esto en la terminal:

lsof -i :5000


Eso te mostrará algo como:

python3   12345   jair   3u  IPv4  ...


Luego mata el proceso con:

kill -9 12345


(Sustituye 12345 por el número de PID que te muestre el comando anterior.)
  
  Para hacer commit
git add . && git commit -m "Actualización completa del sistema: login, usuarios iniciales, mejoras en flujo y correcciones" && git push origin main
