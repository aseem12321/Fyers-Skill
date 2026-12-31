#!/usr/bin/env bash
# Video 7 - Daily routine, run ON YOUR LAPTOP each trading morning (token expires daily at 6:30 AM):
#   1. log in    2. send the new token to the server    3. cron does the rest
# Run from the course folder: bash video07_aws_cron/send_token.sh

set -e                                             # stop at the first error

SERVER="ubuntu@<SERVER_IP>"        # your AWS server
KEY="$HOME/aws-key.pem"            # your AWS key file

.venv/bin/python video02_setup/login.py
scp -i "$KEY" access_token.txt "$SERVER:~/fyers-skills-course/access_token.txt"
echo "Token sent. The cron job will use it today."
