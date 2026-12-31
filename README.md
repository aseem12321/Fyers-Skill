# FYERS Skills: AI Algo Trading Course - Code

One folder per video. Video 1 needs no code. Video 2 is the only setup video; videos 3 to 10 are each one use case.
Change the settings at the top of each file.

Use Python 3.12. The FYERS library does not install cleanly on 3.14.

**Windows (PowerShell), video 2, once** (do not run setup.sh)
```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
npx skills add FyersTech/fyers-skills --all --bypass-audit
copy .env.example .env               # then fill in .env
python video02_setup/login.py
python video02_setup/skill_login.py   # separate login for the Skills
```

**AI assistant (Windows PowerShell), once**
```powershell
irm https://claude.ai/install.ps1 | iex
```
If `claude` is not recognized, add it to PATH:
```powershell
[Environment]::SetEnvironmentVariable("Path", [Environment]::GetEnvironmentVariable("Path","User") + ";$env:USERPROFILE\.local\bin", "User")
$env:Path += ";$env:USERPROFILE\.local\bin"
```
Close PowerShell, open it again, go to the course folder, activate `.venv` and run `claude`.
Claude Code needs a paid Claude plan or an API account, and you pay for your own usage.
Cursor and other tools that load Skills also work.

**Free option: Google Antigravity (instead of Claude Code)**

Needs only a Google account. The free quota is limited and resets weekly.

1. Complete the setup above first (Python, `.venv`, Skills, `.env`).
2. Log in to FYERS (needed daily): `python video02_setup/skill_login.py`
3. Download Antigravity from https://antigravity.google/download and install it.
4. Sign in with Google.
5. Click "Create a Project" > "New Project" and select the course folder.
6. At the bottom right of the chat box, change "Auto" to the option that asks before running commands.
7. Type: `Use the fyers-trading skill and the Python in .venv. Show my FYERS profile and available funds. Don't place any orders.`
8. Read each command before you allow it.

The rest of the course is shown in Claude Code. The same prompts can be tried in Antigravity, but results may differ.

**Setup on Mac or Linux (video 2, once)**
```bash
bash video02_setup/setup.sh          # then fill in .env
source .venv/bin/activate
python video02_setup/login.py        # log in (token expires daily at 6:30 AM, log in again each day)
```

| Video | Use case | Code |
|---|---|---|
| 1 | Intro: algo trading, APIs vs no-code, AI | Not needed |
| 2 | Setup, login, customize the Skills | `bash video02_setup/setup.sh`<br>`python video02_setup/login.py`<br>`video02_setup/skill_edit_example.md` (text edit) |
| 3 | Trend following on NIFTY 50 (EMA crossover) | `python video03_ema_crossover/backtest.py` |
| 4 | Buy the dip on SBIN (RSI) | `python video04_rsi/rsi_backtest.py` |
| 5 | Catch big moves on NIFTY 50 (20-day breakout) | `python video05_breakout/breakout_backtest.py` |
| 6 | Trade the EMA crossover on SBIN (strategy code) | `python video06_strategy_code/live_strategy.py`<br>`python video06_strategy_code/positions_exit.py` |
| 7 | Run it automatically on AWS + cron | `video07_aws_cron/server_setup.sh` (on server)<br>`video07_aws_cron/crontab.txt` (cron line)<br>`video07_aws_cron/run_strategy.py` (what cron runs)<br>`video07_aws_cron/send_token.sh` (daily, on laptop) |
| 8 | Optimize the EMA crossover (Supercharge) | `python video08_supercharge/supercharge.py` |
| 9 | Intraday Opening Range Breakout on NIFTY 50 | `python video09_opening_range/orb_backtest.py` |
| 10 | YouTube 5 EMA strategy | `python video10_youtube_5ema/five_ema_backtest.py` |

**Daily routine for video 7:** the access token expires every day at 6:30 AM. Each trading morning run
`bash video07_aws_cron/send_token.sh` on your laptop (log in + send token to the server). Cron does the rest.

**Safety:** all order scripts are dry runs until you set `LIVE = True`. The video 6 scripts also ask you to type `YES`.
Never share `.env` or `access_token.txt`.