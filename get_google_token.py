"""One-time helper: connect the clinic's Google account so Meet links are created automatically.

1. Follow GOOGLE_MEET_SETUP.md to get a Client ID and Client Secret.
2. Put them in .env (GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET).
3. Run:  python get_google_token.py
   Sign in with the clinic Google account. The refresh token is saved into .env for you.
"""
import http.server, json, os, re, secrets, sys, threading, urllib.parse, urllib.request, webbrowser
from dotenv import load_dotenv

ENV = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
load_dotenv(ENV)
cid, secret = os.environ.get("GOOGLE_CLIENT_ID"), os.environ.get("GOOGLE_CLIENT_SECRET")
if not (cid and secret):
    sys.exit("Add GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET to .env first (see GOOGLE_MEET_SETUP.md).")

PORT, state = 8765, secrets.token_urlsafe(16)
redirect = f"http://localhost:{PORT}/"
url = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode({
    "client_id": cid, "redirect_uri": redirect, "response_type": "code", "access_type": "offline",
    "prompt": "consent", "state": state, "scope": "https://www.googleapis.com/auth/calendar.events"})
result = {}

class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        if q.get("state", [""])[0] == state and "code" in q:
            result["code"] = q["code"][0]
            msg = "Google is connected. You can close this tab and return to the terminal."
        else:
            msg = "Nothing received. Return to the terminal."
        self.send_response(200); self.send_header("Content-Type", "text/plain; charset=utf-8"); self.end_headers()
        self.wfile.write(msg.encode())
        threading.Thread(target=self.server.shutdown, daemon=True).start()
    def log_message(self, *a): pass

print("Opening Google sign-in. If no browser opens, paste this link into one:\n" + url + "\n")
webbrowser.open(url)
http.server.HTTPServer(("localhost", PORT), Handler).serve_forever()
if "code" not in result:
    sys.exit("No authorisation code received.")

req = urllib.request.Request("https://oauth2.googleapis.com/token", urllib.parse.urlencode({
    "code": result["code"], "client_id": cid, "client_secret": secret, "redirect_uri": redirect, "grant_type": "authorization_code"}).encode())
try:
    token = json.load(urllib.request.urlopen(req, timeout=20))
except urllib.error.HTTPError as e:
    sys.exit("Google refused the code: " + e.read().decode())
refresh = token.get("refresh_token")
if not refresh:
    sys.exit("Google did not return a refresh token. Remove the app at https://myaccount.google.com/permissions and run this again.")

text = open(ENV).read()
if re.search(r"^GOOGLE_REFRESH_TOKEN=.*$", text, re.M):
    text = re.sub(r"^GOOGLE_REFRESH_TOKEN=.*$", lambda m: "GOOGLE_REFRESH_TOKEN=" + refresh, text, flags=re.M)
else:
    text += "\nGOOGLE_REFRESH_TOKEN=" + refresh + "\n"
open(ENV, "w").write(text)
print("Saved GOOGLE_REFRESH_TOKEN to .env. Restart the app: video appointments now get Google Meet links automatically.")
