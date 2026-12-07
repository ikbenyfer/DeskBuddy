"""Bouwt dist/DeskBuddyAgent-portable.exe (één bestand, geen installatie nodig).

Gebruik:  python build_exe.py
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
os.chdir(HERE)
sys.path.insert(0, HERE)

# Icoon genereren uit hetzelfde robotgezicht als het tray-icoon.
from deskbuddy_agent.gui import robot_image  # noqa: E402

os.makedirs("build", exist_ok=True)
ico = os.path.join("build", "deskbuddy.ico")
robot_image(256).save(ico, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])

cmd = [
    sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onefile", "--windowed",
    "--name", "DeskBuddyAgent-portable",
    "--icon", ico,
    "--add-data", f"{os.path.join(ROOT, 'VERSION')}{os.pathsep}.",
    "--collect-submodules", "deskbuddy_agent",
    "--collect-submodules", "pycaw",
    "--collect-submodules", "comtypes",
    "--hidden-import", "pystray._win32",
    "--hidden-import", "PIL.ImageTk",
    "--exclude-module", "pytest",
    "run_agent.py",
]
print(" ".join(cmd))
subprocess.check_call(cmd)
print("Klaar:", os.path.join(HERE, "dist", "DeskBuddyAgent-portable.exe"))
