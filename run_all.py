import os
import subprocess
import glob
import shutil
import time

if os.path.exists("payroll_tracker.db"):
    os.remove("payroll_tracker.db")
    print("🗑️ Removed payroll_tracker.db")

# remove old backups but keep the newest one
bak_files = sorted(glob.glob('payroll_tracker.db.bak.*'))
if bak_files:
    # keep only the last one
    to_keep = bak_files[-1]
    for f in bak_files[:-1]:
        try:
            os.remove(f)
            print(f"Removed old backup {f}")
        except Exception:
            pass
    print(f"Kept backup: {to_keep}")

# remove python cache folders
for root, dirs, files in os.walk('.'):
    for d in dirs:
        if d == '__pycache__':
            full = os.path.join(root, d)
            try:
                shutil.rmtree(full)
                print(f"Removed cache: {full}")
            except Exception:
                pass

# Ejecutar inicialización de la base de datos y datos de ejemplo
subprocess.run(["python", "seed_data.py"], check=True)

# Ejecutar la aplicación Flask
subprocess.run(["python", "app.py"], check=True)
