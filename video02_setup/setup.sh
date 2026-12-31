#!/usr/bin/env bash
# Video 2 - Setup. Run from the course folder: bash video02_setup/setup.sh

set -e                                             # stop at the first error

python3 --version                                  # needs Python 3.10+
python3 -m venv .venv                              # virtual environment
.venv/bin/pip install -r requirements.txt          # fyers-apiv3, pandas, python-dotenv, quantstats
npx skills add FyersDev/fyers-skills --all         # Fyers AI Skills (needs Node.js/npm)
cp -n .env.example .env                            # then fill in your App ID, Secret ID, redirect URI
