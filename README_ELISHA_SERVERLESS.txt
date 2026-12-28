ELISHA Telegram Serverless live smoke test
==========================================

From the ELISHA-SERVERLESS checkout in Termux, install and use the pinned CLI.

  cd ~/ELISHA-SERVERLESS
  git switch main
  git pull --ff-only origin main
  npm ci
  npx --no-install tgcloud login

Paste the bot token at the hidden login prompt. Keep the token and CLI state
off Git. Owner commands and the Mini App use Telegram ID 8949872235.

Prepare SQLite before the webhook cutover.

  npx --no-install tgcloud migrate --local --dry-run
  npx --no-install tgcloud migrate --local --safe
  npx --no-install tgcloud migrate --local --dry-run

If changes remain, review them with the interactive
`npx --no-install tgcloud migrate --local` command. Never approve drops or
manual changes unless they are part of your intended database migration.
For a fresh database, verify that schema creation completed before proceeding.

Stop the Termux bot's polling or webhook consumer before pushing. Save its
database and configuration if you need to roll back. Push and verify from the
same checkout.

  npx --no-install tgcloud push
  npx --no-install tgcloud webhook
  npx --no-install tgcloud migrate --dry-run

Copy the HTTPS Mini App URL shown by the push. In the Owner's private chat,
send `/setminiappurl https://<deployed-app-host>` and use `/app` to open it.
A fresh database starts with an empty question bank. Seed it separately if the
smoke test includes quiz delivery.

Basic group, Settings, anti-spam, warnings and Mini App boot need no external
secrets beyond the Telegram bot login. For AI smoke tests, configure one
provider key in the Owner's private chat, such as
`/setenv GEMINI_API_KEY=<key>` or `/setenv GROQ_API_KEY=<key>`.
For MTProto-dependent bio and username checks, use
`/setworker https://<worker-host> <worker-secret>` in the same private chat.
The worker must use the matching secret and an authorized Telethon session.
Leave payment integrations out of the smoke test unless the checkout and
settlement configuration have been verified for that bot.

Check `/start`, `/menu`, `/settings`, an Anti-Spam toggle and its matching
guard, a warning in a test group, and `/app` from the Owner and a member.
