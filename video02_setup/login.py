# Video 2 - Log in to Fyers, save the access token, show profile and funds.
import urllib.parse
import webbrowser
from pathlib import Path

from dotenv import dotenv_values
from fyers_apiv3 import fyersModel

import socket
import urllib3.util.connection
urllib3.util.connection.allowed_gai_family = lambda: socket.AF_INET

ROOT = Path(__file__).resolve().parents[1]
env = dotenv_values(ROOT / ".env")

session = fyersModel.SessionModel(
    client_id=env["FYERS_APP_ID"],
    secret_key=env["FYERS_SECRET_ID"],
    redirect_uri=env["FYERS_REDIRECT_URI"],
    response_type="code",
    grant_type="authorization_code",
)

# 1. Open the Fyers login page
url = session.generate_authcode()
print("Log in here:\n", url)
webbrowser.open(url)

# 2. Paste the URL Fyers redirects you to
redirected = input("\nPaste the redirected URL: ").strip()
auth_code = urllib.parse.parse_qs(urllib.parse.urlparse(redirected).query)["auth_code"][0]

# 3. Exchange it for an access token and save it
session.set_token(auth_code)
token = session.generate_token()["access_token"]
(ROOT / "access_token.txt").write_text(token)
print("\nLogged in. Token saved to access_token.txt (keep it private).")

# 4. Verify: profile and funds
fyers = fyersModel.FyersModel(client_id=env["FYERS_APP_ID"], token=token, log_path="")
profile = fyers.get_profile()["data"]
print("\nName:", profile["name"], "| Client ID:", profile["fy_id"])
for f in fyers.funds()["fund_limit"]:
    print(f"{f['title']:<28} Rs {f['equityAmount']:,.2f}")

# 5. Static IP test: cancel an order ID that does not exist
res = fyers.cancel_order(data={"id": "1"})
print("\nStatic IP test response:", res)
text = str(res).lower()
if "whitelisted" in text or "algo orders are not allowed" in text:
    print("FAILED: order requests are blocked from this IP or app.")
else:
    print("No IP block in this response.")

import requests
ip = requests.get("https://api.ipify.org", timeout=10).text
print("Your current public IP:", ip)
print("Orders work only if this IP is whitelisted on your FYERS app.")