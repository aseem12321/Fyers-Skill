#!/usr/bin/env bash
# Video 7 - Run ON THE AWS SERVER (Ubuntu) after copying the course folder to it:
#   scp -i ~/aws-key.pem -r fyers-skills-course ubuntu@<SERVER_IP>:~
#   ssh -i ~/aws-key.pem ubuntu@<SERVER_IP>
#   cd fyers-skills-course && bash video07_aws_cron/server_setup.sh

set -e                                             # stop at the first error

sudo apt update && sudo apt install -y python3-venv     # Python tools
sudo timedatectl set-timezone Asia/Kolkata              # server clock to IST, so cron times = market times
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp -n .env.example .env                                 # then fill in your App ID, Secret ID, redirect URI
echo "Done. Now: nano .env, send the token from your laptop, then: crontab -e (see crontab.txt)"
