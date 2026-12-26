====================================================================
ELISHA HYBRID — 95% TELEGRAM SERVERLESS + 5% RAILWAY TELETHON WORKER
====================================================================

STEP 1: EXTRACT & LINK TO ELISHA BOT
  unzip -o /sdcard/Download/elisha_serverless_v1.zip -d ~
  cd ~/elisha-serverless
  npm install
  npx tgcloud login          # Paste ELISHA BOT_TOKEN when prompted

STEP 2: PUSH CODE + APPLY SERVERLESS SQLITE SCHEMA
  npx tgcloud push
  npx tgcloud migrate        # Approve schema creation

STEP 3: MIGRATE ALL 14,959 QUESTIONS + USERS + GROUPS + SETTINGS + .ENV
  python3 migrate_elisha_to_serverless.py --source ~/ELISHA\ BOT \
      --worker-url https://YOUR-RAILWAY-APP.up.railway.app \
      --worker-secret YOUR_WORKER_SECRET

  (Resume-safe: if internet drops, just re-run the same command!)

STEP 4: VERIFY LIVE BOT
  - Open ELISHA DM -> send `/start` -> should show 14,959 questions & Railway Worker 🟢 Online!
  - Test `/quiz`, `/qbstats`, `/settings`, `/leaderboard`, `/worker`, `.copy`, `/delete 1d`.
