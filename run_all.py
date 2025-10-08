import os
import subprocess

if os.path.exists("payroll_tracker.db"):
    os.remove("payroll_tracker.db")
    print("🗑️ Removed payroll_tracker.db")

# Ejecutar inicialización de la base de datos y datos de ejemplo
subprocess.run(["python", "seed_data.py"], check=True)

# Ejecutar la aplicación Flask
subprocess.run(["python", "app.py"], check=True)
