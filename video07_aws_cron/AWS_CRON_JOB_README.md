# AWS Cron Job README

**Run your Fyers trading strategy automatically on an AWS server, without keeping your laptop on.**

This guide follows the video step by step. It is written so that someone with no technical background can follow it. Every command is given in full, and each one has an example, so you only need to copy, change the marked part, and paste.

**About the examples in this guide**

- The example Windows user name is `aman`. Use your own user name in its place.
- The example server IP is `22.222.22.222`. Use your own server's IP in its place.
- Wherever you see capital words like `YOUR_SERVER_IP` or `YOUR_USERNAME`, replace them with your own value. The line marked **Example** shows how the finished command looks.

## 1. What you will have at the end

- A small computer in the cloud (an AWS server) that stays on all day.
- Your course folder (`fyers-skills-course`) copied onto that server.
- A timer (called a **cron job**) that runs the strategy by itself every 15 minutes during market hours, Monday to Friday.
- A log file where you can read what the strategy did each time it ran.

The strategy used here is the 20/50 EMA crossover on SBIN from video 6. Every 15 minutes it checks the signal, buys or sells if needed, and exits any open position after 3:00 PM.

## 2. Words used in this guide

| Word | What it means in simple language |
|---|---|
| AWS | Amazon Web Services. A company that rents out computers over the internet. |
| EC2 instance / server | The computer you rent from AWS. It stays on 24 hours, so your strategy does not depend on your laptop. |
| Region | The city where the rented computer physically sits. We use Mumbai. |
| Key pair (.pem file) | A password file. AWS gives it to you once. Whoever has this file can log in to your server, so keep it safe. |
| Public IP | The address of your server on the internet. It is four numbers with dots, for example `22.222.22.222`. |
| SSH | The way to log in to the server from your laptop and type commands on it. |
| Security group / port | The server's gatekeeper. A port is a numbered door. We open door 8080 so we can use the editor in the browser. |
| code-server | VS Code running inside your browser. It lets you see the server's files and use a terminal without any extra software. |
| Terminal | A window where you type commands instead of clicking buttons. |
| .env file | A small file that holds your Fyers App ID and Secret ID. |
| Access token | A one-day pass that Fyers gives after you log in. It expires every day at 6:30 AM. |
| Cron job | An alarm clock for the server. You tell it "run this command at these times" and it does it by itself. |
| Log file | A diary. Every time the strategy runs, it writes one entry in `strategy.log`. |

## 3. What you need before you start

- An AWS account that you can log in to.
- A Windows laptop (the video uses Windows; Mac and Linux notes are given where they differ).
- The `fyers-skills-course` folder on your laptop.
- Your Fyers API app details from video 2: App ID, Secret ID and redirect URI.
- About 20 to 30 minutes.

**Cost:** the server type used in the video (t3.small) is shown at about 0.0224 USD per hour for Linux in the Mumbai region. AWS charges for every hour the server is running, and adds a small hourly charge for the public IP address. AWS marks t3.small as "Free tier eligible", so on a new free-tier account it may cost little or nothing; check your own account's free-tier status. Stop or terminate the server when you no longer need it (see section 18).

## 4. The steps at a glance

1. Create the server on AWS.
2. Open port 8080 on the server.
3. Log in to the server from your laptop.
4. Install code-server (VS Code in the browser).
5. Open code-server in your browser.
6. Copy the course folder to the server.
7. Run the setup script.
8. Fill in your Fyers details.
9. Log in to Fyers to get today's token.
10. Add the cron job.
11. Check that it is running.

## 5. Step 1: Create the server on AWS

1. Log in to the AWS Console.
2. At the top right, check the region. Choose an Indian region: **Asia Pacific (Mumbai)**.
3. In the search bar at the top, type **EC2** and open it.
4. Click **Instances**, then **Launch instances**.
5. **Name:** type a name. Example: `fyersserver`
6. **Application and OS Images:** click **Ubuntu**. Leave the version it selects (the video shows Ubuntu Server 26.04 LTS, 64-bit x86).
7. **Instance type:** search for **t3.small** and select it (2 vCPU, 2 GB memory).
8. **Key pair (login):** click **Create new key pair** and fill it like this:
    - Key pair name: `fyersKey`
    - Key pair type: **RSA**
    - Private key file format: **.pem**
    - Click **Create key pair**. A file named `fyersKey.pem` downloads.
9. Save that file inside the `.ssh` folder of your Windows user. Example: `C:\Users\aman\.ssh`. If you cannot see a `.ssh` folder there, create a new folder with exactly that name and save the file inside it.
10. **Network settings:** keep **Create security group** selected. "Allow SSH traffic" is already ticked. Also tick the other two boxes: allow HTTPS traffic and allow HTTP traffic.
11. **Storage:** leave the default (8 GB).
12. Click **Launch instance**. You will see a green "Success" message.
13. Click **Instances** again. Your server appears in the list. Click the refresh button until **Instance state** shows **Running** and **Status check** shows **3/3 checks passed**. This takes a few minutes. You can do Step 2 while you wait.

**Important:** AWS lets you download the key file only once. If you lose it, you cannot log in to this server again.

## 6. Step 2: Open port 8080

code-server works on door number 8080. By default that door is closed, so we open it.

1. In the Instances list, tick the box next to your server.
2. In the lower half of the page, open the **Security** tab.
3. Click the security group link. Example: `sg-0f19af5836eccf1d0 (launch-wizard-156)`
4. Click **Edit inbound rules**, then **Add rule**.
5. Type: **Custom TCP**. Port range: `8080`. Source: **Anywhere-IPv4** (it shows as `0.0.0.0/0`).
6. Click **Save rules**.

You should now see four inbound rules:

| Type | Port | Source | Used for |
|---|---|---|---|
| SSH | 22 | 0.0.0.0/0 | Logging in from your laptop |
| HTTP | 80 | 0.0.0.0/0 | Normal web traffic |
| HTTPS | 443 | 0.0.0.0/0 | Secure web traffic |
| Custom TCP | 8080 | 0.0.0.0/0 | code-server in the browser |

## 7. Step 3: Log in to the server from your laptop

**First, copy your server's IP.** In the Instances list, tick your server. In the **Details** tab, copy the **Public IPv4 address**. Example: `22.222.22.222`

1. On Windows, open **Command Prompt** (press the Windows key, type `cmd`, press Enter). It opens in your user folder. Example: `C:\Users\aman>`
2. Go to the folder where you saved the key, then list its files:

```
cd .ssh
dir
```

Example of what you will see. The key file `fyersKey.pem` must be in the list:

```
C:\Users\aman>cd .ssh

C:\Users\aman\.ssh>dir
 Directory of C:\Users\aman\.ssh

31-12-2026  09:49             1,678 fyersKey.pem
```

3. Run this first command for the key file. If a window pops up, simply close it.

```
fyersKey.pem /inheritance:r
```

4. Run this second command. Put your own Windows user name in place of `YOUR_USERNAME`, inside the double quotes, followed by `:R` (capital R). Your user name is the name you see in `C:\Users\...`. If a window pops up, simply close it.

```
fyersKey.pem /grant:r "YOUR_USERNAME:R"
```

Example (the user name is aman):

```
fyersKey.pem /grant:r "aman:R"
```

On Mac or Linux, skip the two commands above and run this one instead: `chmod 400 fyersKey.pem`

5. Check on the AWS page that your server now shows **3/3 checks passed**. Then connect to it. Put your own server IP in place of `YOUR_SERVER_IP`:

```
ssh -i fyersKey.pem ubuntu@YOUR_SERVER_IP
```

Example (the server IP is 22.222.22.222):

```
ssh -i fyersKey.pem ubuntu@22.222.22.222
```

This short form works because you are already inside the `.ssh` folder. If you run it from any other folder, write the full path of the key file. Example:

```
ssh -i C:\Users\aman\.ssh\fyersKey.pem ubuntu@22.222.22.222
```

6. The first time, it asks "Are you sure you want to continue connecting?". Type `yes` and press Enter.

Example of what you will see when you are in:

```
Welcome to Ubuntu 26.04.1 LTS (GNU/Linux 7.0.0-1021-aws x86_64)
...
ubuntu@ip-172-31-15-143:~$
```

From now on, whatever you type in this window runs on the server, not on your laptop.

## 8. Step 4: Install code-server

Copy the whole block below, paste it into the server window (right-click pastes in Command Prompt) and press Enter. It takes a few minutes.

Before pasting, change `CHANGE-THIS-PASSWORD` to a password of your own. You will type this password in the browser in the next step.

```
sudo bash -c '
apt update -y &&
apt upgrade -y &&
apt install -y software-properties-common tmux curl &&
add-apt-repository -y ppa:deadsnakes/ppa &&
apt update -y &&
apt install -y python3.12 python3.12-venv python3-pip &&

# Install code-server
curl -fsSL https://code-server.dev/install.sh | sh &&

# Create config with password auth
mkdir -p /home/ubuntu/.config/code-server &&
cat <<EOF >/home/ubuntu/.config/code-server/config.yaml
bind-addr: 0.0.0.0:8080
auth: password
password: "CHANGE-THIS-PASSWORD"
cert: false
EOF

# Set ownership
chown -R ubuntu:ubuntu /home/ubuntu/.config/code-server &&

# Restart service
systemctl enable --now code-server@ubuntu &&
systemctl restart code-server@ubuntu
'
```

Example of the password line after you change it:

```
password: "Aman@Fyers#2026"
```

Do not copy this example password. Make your own, because anyone on the internet can reach this login page.

**What this block does:**

- Updates the server's software.
- Installs Python and a few helper tools.
- Installs code-server.
- Sets it to listen on port 8080 and to ask for your password.
- Starts it, and makes it start again automatically if the server restarts.

It is finished when the scrolling stops and you see the `ubuntu@ip-...:~$` line again.

## 9. Step 5: Open code-server in your browser

1. Open a new browser tab and type this address. Put your own server IP in place of `YOUR_SERVER_IP`:

```
http://YOUR_SERVER_IP:8080
```

Example:

```
http://22.222.22.222:8080
```

2. The browser shows "Not secure". This is expected, because the address uses http and not https.
3. On the "Welcome to code-server" page, type the password you chose in Step 4 and click **Submit**.
4. The first time, the screen may be blank with no files. Click the folder icon (Open Folder), keep the path `/home/ubuntu` and click **OK**.
5. If it asks whether you trust the folder, choose to trust it. You can also close the "insecure context" warning by clicking **I understand**.

You now see VS Code in the browser. The file list on the left shows the server's home folder (`/home/ubuntu`).

## 10. Step 6: Copy the course folder to the server

1. On your laptop, open File Explorer and find the `fyers-skills-course` folder.
2. Drag the whole folder and drop it on the file list (Explorer panel) on the left side of code-server.
3. Wait for the upload to finish. The folder now appears in the list with its sub-folders (`video02_setup`, `video07_aws_cron` and so on).

Tip: if your folder on the laptop contains a `.venv` folder, you do not need to upload it. The setup script creates a fresh one on the server.

The files that matter for this video are inside `video07_aws_cron`:

| File | What it is for |
|---|---|
| `server_setup.sh` | One-time setup on the server. |
| `run_strategy.py` | The strategy. Cron runs this file. |
| `crontab.txt` | The ready-made cron line that you copy. |
| `send_token.sh` | Optional. Logs in on your laptop and sends the daily token to the server. |

## 11. Step 7: Run the setup script

1. In code-server, open a terminal: click the menu (three lines at the top left), then **Terminal**, then **New Terminal**. You can also press **Ctrl+J**. A terminal opens at the bottom.
2. Run these two commands, one after the other:

```
cd fyers-skills-course
bash video07_aws_cron/server_setup.sh
```

Example of the last line you will see when it is finished:

```
Done. Now: nano .env, send the token from your laptop, then: crontab -e (see crontab.txt)
```

**What the setup script does:**

- Installs the Python tools it needs.
- Sets the server clock to Indian time (IST). This is why the cron times later match market times.
- Creates a private Python workspace in a folder named `.venv`.
- Installs the required packages (Fyers API, pandas and others) from `requirements.txt`.
- Creates a `.env` file from `.env.example`, if one is not already there.

Tip: files ending in `.sh` are run with the word `bash` in front. Files ending in `.py` are run with `python` in front.

## 12. Step 8: Fill in your Fyers details

1. In the file list, open `fyers-skills-course` and click the file named `.env`.
2. It has three lines. Put the details of your own Fyers API app after each `=` sign:

```
FYERS_APP_ID=YOUR_APP_ID
FYERS_SECRET_ID=YOUR_SECRET_ID
FYERS_REDIRECT_URI=YOUR_REDIRECT_URI
```

Example (dummy values, yours will be different):

```
FYERS_APP_ID=AB12CD34EF-100
FYERS_SECRET_ID=XY98ZW76UV
FYERS_REDIRECT_URI=https://127.0.0.1:8080/
```

3. The redirect URI must be exactly the same as the one saved in your Fyers API app.
4. Save the file with **Ctrl+S**.

**Never share the .env file.** It is the key to your trading account.

## 13. Step 9: Log in to Fyers to get today's token

In the code-server terminal, run these two commands, one after the other:

```
source .venv/bin/activate
python3 video02_setup/login.py
```

1. The terminal prints "Log in here:" and a long link. Copy the link and open it in a new browser tab.
2. Log in to Fyers as usual.
3. After login, the browser moves to a new address. The page itself may look blank or show an error; that is fine. Copy the **complete address** from the address bar. It contains `auth_code=`.
4. Go back to the terminal, paste that address where it says "Paste the redirected URL" and press Enter.

Example of the address you copy from the address bar (shortened; the real one is very long):

```
https://127.0.0.1:8080/?s=ok&code=200&auth_code=eyJ0eXAiOiJKV1Qi...&state=None
```

Example of what you will see if it worked (your own name, client ID and balances):

```
Logged in. Token saved to access_token.txt (keep it private).

Name: AMAN KUMAR | Client ID: XA12345
Total Balance                Rs 25,000.00
Available Balance            Rs 25,000.00
```

A file named `access_token.txt` also appears in the folder. That file is today's pass.

**The token expires every day at 6:30 AM.** You must repeat this step every trading morning before 9:15 AM. If you skip it, the strategy will not trade and the log will say "Login expired".

## 14. Step 10: Add the cron job

1. In the file list, open `video07_aws_cron/crontab.txt` and copy line 5. It is this line (nothing in it needs to be changed):

```
1,16,31,46 9-15 * * 1-5 cd ~/fyers-skills-course && .venv/bin/python video07_aws_cron/run_strategy.py >> strategy.log 2>&1
```

2. In the terminal, run:

```
crontab -e
```

3. The first time, it may ask which editor to use. Choose **nano** by typing its number and pressing Enter. Example: type `1` if the list shows `1. /bin/nano`.
4. A text file opens inside the terminal. Paste the cron line on a line of its own. The lines starting with `#` are only notes; leave them.
5. Save and exit: press **Ctrl+O**, then **Enter**, then **Ctrl+X**.

Example of what you will see after saving:

```
crontab: installing new crontab
```

### What the cron line means

| Part | Meaning |
|---|---|
| `1,16,31,46` | At minute 1, 16, 31 and 46 of the hour. That is 1 minute after each 15-minute candle closes. |
| `9-15` | Only in the hours from 9 AM to 3 PM. |
| `* *` | Every day of the month, every month. |
| `1-5` | Monday to Friday only. |
| `cd ~/fyers-skills-course` | Go into the course folder. |
| `.venv/bin/python video07_aws_cron/run_strategy.py` | Run the strategy file. |
| `>> strategy.log 2>&1` | Add everything it prints, including errors, to the end of strategy.log. |

Example of one day: the timer fires 28 times, from 9:01 to 15:46. The strategy itself checks the clock and does nothing outside 9:15 to 15:30, so the runs at 9:01, 15:31 and 15:46 only write "Market closed". The 25 working runs are from 9:16 to 15:16. The last two (15:01 and 15:16) only exit an open position; they never open a new one.

## 15. Step 11: Check that it is running

**Check that the cron service is on:**

```
sudo systemctl status cron
```

Example of what you will see. Look for **active (running)**:

```
cron.service - Regular background program processing daemon
     Loaded: loaded (/usr/lib/systemd/system/cron.service; enabled; preset: enabled)
     Active: active (running) since Thu 2026-12-31 09:50:57 IST; 19min ago
```

Press **q** if it does not return to the prompt.

**Read the last entries of the log:**

```
tail -n 20 ~/fyers-skills-course/strategy.log
```

If cron has not run yet, you will see this message. It is not a problem. Wait for the next scheduled minute (1, 16, 31 or 46 past the hour) and run the command again.

```
tail: cannot open '/home/ubuntu/fyers-skills-course/strategy.log' for reading: No such file or directory
```

Example of what you will see after cron has run twice:

```
--- 2026-12-31 10:16 ---
Close 1076.3  signal BEARISH  holding 0
No action.

--- 2026-12-31 10:31 ---
Close 1072.7  signal BEARISH  holding 0
No action.
```

A new entry is added every 15 minutes.

### How to read a log entry

| Log text | Meaning |
|---|---|
| `Close 1076.3` | Closing price of the last completed 15-minute candle. |
| `signal BULLISH` or `signal BEARISH` | Bullish means the 20 EMA is above the 50 EMA. Bearish means it is below. |
| `holding 0` | How many shares you currently hold in this stock (intraday). |
| `No action.` | Nothing needed to be bought or sold this time. |
| `Order: BUY 1 NSE:SBIN-EQ` | The strategy decided to buy (or SELL to exit). |
| `DRY RUN - nothing sent.` | LIVE is False, so the order was only written in the log and not sent to Fyers. |
| `Placed: ...` | LIVE is True and a real order was sent to Fyers. |
| `Market closed. Nothing to do.` | It ran outside market hours or on a weekend. |
| `No candles today (market holiday?).` | The market is closed today. |
| `Login expired...` | Today's token is missing or old. Do Step 9 again. |

## 16. Strategy settings and real money

Open `video07_aws_cron/run_strategy.py`. The settings are at the top of the file:

| Setting | Value in the course file | Meaning |
|---|---|---|
| `LIVE` | False | False = practice mode, no real orders. True = real orders with real money. |
| `SYMBOL` | NSE:SBIN-EQ | The stock to trade. |
| `QTY` | 1 | Number of shares per order. |
| `FAST, SLOW` | 20, 50 | The two EMA lengths. |
| `MARKET_OPEN, MARKET_CLOSE` | 9:15, 15:30 | The strategy does nothing outside these times. |
| `SQUARE_OFF` | 15:00 | From this time it only exits open positions, before the broker's own auto square-off. |

Example of changing a setting, to trade 5 shares of Reliance instead of 1 share of SBIN:

```
SYMBOL = "NSE:RELIANCE-EQ"
QTY = 5
```

**Keep LIVE = False first.** Let it run for a few days and read the log. Change it to `LIVE = True` only when the dry-run entries look correct to you. In the video LIVE is set to True, which means real orders can be placed. Save the file with Ctrl+S after any change; the next cron run picks it up automatically.

## 17. Your daily routine

1. Before 9:15 AM on each trading day, get a fresh token. Open code-server in the browser (example: `http://22.222.22.222:8080`), open the terminal and run:

```
cd ~/fyers-skills-course
source .venv/bin/activate
python3 video02_setup/login.py
```

2. Follow the same login steps as in Step 9.
3. That is all. Cron runs the strategy for the rest of the day.
4. Whenever you want, read the log with the `tail` command from Step 11.

**Other way (from your laptop):** the course also includes `video07_aws_cron/send_token.sh`. It logs in on your laptop and copies the new token to the server in one go. Open the file and set these two lines:

```
SERVER="ubuntu@YOUR_SERVER_IP"
KEY="PATH_OF_YOUR_KEY_FILE"
```

Example:

```
SERVER="ubuntu@22.222.22.222"
KEY="$HOME/.ssh/fyersKey.pem"
```

Then run it from the course folder on your laptop. It needs a bash terminal, so on Windows use Git Bash or WSL:

```
bash video07_aws_cron/send_token.sh
```

## 18. How to stop

**Stop the automatic runs** (as shown at the end of the video):

1. Run `crontab -e`
2. Put a `#` at the very start of the cron line.
3. Save with **Ctrl+O**, **Enter**, **Ctrl+X**.

Example of the line after you switch it off:

```
#1,16,31,46 9-15 * * 1-5 cd ~/fyers-skills-course && .venv/bin/python video07_aws_cron/run_strategy.py >> strategy.log 2>&1
```

To switch it on again, remove the `#` and save.

**Pause the server:** in AWS, tick the server, then **Instance state** > **Stop instance**. You stop paying for running hours; only a small storage charge continues. The public IP address usually changes when you start it again.

**Delete the server forever:** **Instance state** > **Terminate instance**. Everything on it is deleted.

## 19. If something goes wrong

| Problem | What to do |
|---|---|
| SSH says "UNPROTECTED PRIVATE KEY FILE" or "bad permissions" | Make sure `fyersKey.pem` is saved inside your own user's `.ssh` folder (example: `C:\Users\aman\.ssh`) and run the `ssh` command from inside that folder. |
| SSH says "Connection timed out" | Check that the server is Running with 3/3 checks passed, that you used the current Public IPv4 address, and that the SSH rule (port 22) exists in the security group. |
| SSH says "Permission denied (publickey)" | Use the user name `ubuntu` and the same key file you chose while creating the server. |
| The browser cannot open the 8080 address | Check that the 8080 rule was saved (Step 2), that the address starts with `http://` and not `https://`, and that the install block in Step 4 finished without errors. |
| code-server does not accept the password | On the server run `cat ~/.config/code-server/config.yaml` to see the password that was saved. |
| "No such file or directory" for strategy.log | Cron has not run yet. Wait for minute 1, 16, 31 or 46 of the hour, between 9 AM and 3 PM, Monday to Friday. |
| Log says "Login expired" | Do Step 9 again to get today's token. |
| Log says "Market closed. Nothing to do." | Normal outside 9:15 to 15:30 and on weekends. |
| Cron runs at the wrong time | Run `timedatectl`. Time zone should be Asia/Kolkata. If not, run `sudo timedatectl set-timezone Asia/Kolkata` and then `sudo systemctl restart cron`. |
| Not sure if the cron line was saved | Run `crontab -l`. It prints the saved cron lines. |
| The server IP changed | This happens after a stop and start. Copy the new Public IPv4 address from the Instances page and use it everywhere. |

## 20. Safety checklist

- Never share `fyersKey.pem`, `.env` or `access_token.txt`.
- Use a strong code-server password. Port 8080 is open to the whole internet, and the page uses plain http.
- For better safety, change the Source of the 8080 and SSH rules from `0.0.0.0/0` to **My IP**, so only your own internet connection can reach the server.
- Keep `LIVE = False` until you have watched the dry runs and trust them.
- Stop or terminate the server when you are not using it, so you are not charged.

## 21. Quick command list

The examples use the dummy server IP `22.222.22.222` and the dummy user name `aman`.

| Task | Command (example) |
|---|---|
| Go to the key folder (Windows) | `cd .ssh` |
| Log in to the server | `ssh -i fyersKey.pem ubuntu@22.222.22.222` |
| Open the editor in the browser | `http://22.222.22.222:8080` |
| Go to the course folder | `cd ~/fyers-skills-course` |
| One-time setup | `bash video07_aws_cron/server_setup.sh` |
| Switch on the Python workspace | `source .venv/bin/activate` |
| Daily login | `python3 video02_setup/login.py` |
| Edit the cron timer | `crontab -e` |
| See the saved cron lines | `crontab -l` |
| Check the cron service | `sudo systemctl status cron` |
| Read the log | `tail -n 20 ~/fyers-skills-course/strategy.log` |
