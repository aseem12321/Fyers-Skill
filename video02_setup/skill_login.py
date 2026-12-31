# Video 2 - Log in for the FYERS Skills, using the same .env as login.py
import os
import runpy
import socket
from pathlib import Path

import urllib3.util.connection
from dotenv import dotenv_values

urllib3.util.connection.allowed_gai_family = lambda: socket.AF_INET

ROOT = Path(__file__).resolve().parents[1]
os.environ.update({k: v for k, v in dotenv_values(ROOT / ".env").items() if v})

script = ROOT / ".agents" / "skills" / "fyers-trading" / "scripts" / "fyers_login.py"
if not script.exists():
    raise SystemExit("Skills not installed. Run: npx skills add FyersTech/fyers-skills --all --bypass-audit")

import sys
sys.argv = [str(script)]
runpy.run_path(str(script), run_name="__main__")
