import os, subprocess
if os.path.exists('payroll_tracker.db'):
    os.remove('payroll_tracker.db')
    print('🗑️ Removed payroll_tracker.db')
subprocess.run(['python','seed_data.py'], check=True)
subprocess.run(['python','app.py'], check=True)
