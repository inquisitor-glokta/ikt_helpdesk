"""Samostalna skripta za bekap (Task Scheduler): python backup.py"""
import os
import sqlite3
from datetime import datetime

BASE = os.path.abspath(os.path.dirname(__file__))
SRC = os.path.join(BASE, "ikt_helpdesk.db")
DST_DIR = os.path.join(BASE, "backups")
KEEP = 14

os.makedirs(DST_DIR, exist_ok=True)
dest = os.path.join(DST_DIR, "ikt_helpdesk_%s.db" % datetime.now().strftime("%Y%m%d_%H%M%S"))
s = sqlite3.connect(SRC)
d = sqlite3.connect(dest)
s.backup(d)
d.close()
s.close()
files = sorted(f for f in os.listdir(DST_DIR) if f.startswith("ikt_helpdesk_") and f.endswith(".db"))
for old in files[:-KEEP]:
    os.remove(os.path.join(DST_DIR, old))
print("Bekap napravljen:", dest)
