# Deploy on Render
1. Create a **private** GitHub repository and upload this folder's contents with `git add .` (.gitignore leaves out passwords and patient data; do not drag and drop on github.com, which ignores it).
2. In Render choose **New > Blueprint** and pick the repository.
3. Enter DOCTOR_PASSWORD (12+ characters). VIJAYA_PASSWORD, PRABHU_PASSWORD and the Telegram values can be left blank if unused.
4. Apply. Open the .onrender.com address, sign in, and test one video call.

The blueprint uses a paid plan with a 5 GB disk, because the free plan erases data on every restart.
The new site starts with an empty database.

## If you created a Web Service by hand instead of a Blueprint
- Build command: `pip install -r requirements.txt`
- Start command: `bash start.sh`
- Add a disk mounted at `/var/data`
- Environment: DATA_DIR=/var/data, TZ=Asia/Kolkata, SECRET_KEY (long random text), DOCTOR_PASSWORD
