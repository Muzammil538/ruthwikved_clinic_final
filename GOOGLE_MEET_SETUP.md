# Automatic Google Meet links (one-time setup, about 10 minutes)

The app already creates a fresh Google Meet room for every video appointment once it is
**accepted and marked paid**. Google emails the calendar invite (with the Meet link) to the
patient and the doctor. It only needs permission from one Google account, the clinic's.

1. Go to https://console.cloud.google.com and create a project (for example "Ruthwikved Clinic").
2. **APIs & Services > Library**: search "Google Calendar API" and press **Enable**.
3. **APIs & Services > OAuth consent screen** (Google Auth Platform): choose **External**, fill in the app
   name and your email, add the scope `.../auth/calendar.events`, add the clinic Google account as a test user.
4. **Important:** press **Publish app** (status "In production"). If it stays in "Testing", Google
   expires the connection after 7 days and Meet links stop. You may see an "unverified app" warning
   when signing in; that is normal for an app only you use. Choose Advanced > Continue.
5. **Credentials > Create credentials > OAuth client ID > Desktop app**. Copy the Client ID and Client secret.
6. Put them in `.env`:
   ```
   GOOGLE_CLIENT_ID=...
   GOOGLE_CLIENT_SECRET=...
   ```
7. In this folder run `python get_google_token.py`, sign in with the clinic Google account and allow access.
   `GOOGLE_REFRESH_TOKEN` is written into `.env` for you.
8. Restart the app. Done.

## How it behaves
- The link is created when a video appointment is both **Confirmed** and **Paid**, so patients cannot
  join before payment. A doctor can also use **Create Meet link** in the row menu if it ever fails.
- If Google is not connected or fails, the doctor's own Meet link (Edit Profile) is used, then the built-in video call.
- Events are created in the clinic Google account's calendar. Keep `.env` private.
