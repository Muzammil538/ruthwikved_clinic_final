RUTHWIKVED CLINIC - FLASK STARTER

1. Install Python 3.10+.
2. Open Command Prompt in this folder.
3. Run:
   py -m venv .venv
   .venv\Scripts\activate
   python -m pip install -r requirements.txt
4. Set a strong doctor password before first run in Windows CMD:
   set DOCTOR_EMAIL=doctor@ruthwikvedclinic.in
   set DOCTOR_PASSWORD=YourStrongUniquePassword123!
   set SECRET_KEY=YourLongRandomSecretKey
   python app.py
5. Open http://127.0.0.1:5000

The database clinic.db is created automatically. The first doctor account is seeded at startup only if its email does not already exist. If you change the doctor password after the account already exists, it will NOT reset the existing password automatically.

Patient registration is public. Doctor accounts must not be registered by the public. Login is shared and the role determines the dashboard.

Adding doctors:
- Sign in with an existing doctor account and open Doctor Dashboard.
- Use "Add a Doctor to the Directory" to create the account and enter the doctor's verified profile details and photo.
- Active profiles are shown on the home page and doctor directory, and can be selected when a patient books.

IMPORTANT:
- This is a starter/demo, not a production-ready clinical system.
- Payments are recorded as Pending; there is no payment gateway.
- Confirmed and clinic-marked-paid video appointments open an embedded Jitsi Meet room during the scheduled time window. Jitsi is an external service; calls require an internet connection and are not recorded or stored by this application.
- No real email/SMS notifications are included.
- Before using real patient data, deploy with HTTPS, strong secrets, backups, access auditing, retention policy, malware scanning, consent/privacy notices and a security review. Use a compliant payment provider rather than storing payment credentials.
- Uploaded reports are private through the app route; protect the server filesystem and backups.
