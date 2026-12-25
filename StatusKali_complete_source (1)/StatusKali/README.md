# StatusKali

Mobile-first Flask + SQLite creator app. All photo/poster composition and PNG export run in the browser Canvas API. Flask stores accounts, payment submissions, entitlements and bio-page links.

## Run locally
1. Python 3.10+ recommended.
2. `python -m venv .venv` then activate it.
3. `pip install -r requirements.txt`
4. Copy `.env.example` to `.env`, set `SECRET_KEY` and `ADMIN_PASSWORD`.
5. `python -m flask --app app run --debug`
6. Open http://127.0.0.1:5000

`python-dotenv` is installed; Flask loads `.env` automatically when using the Flask CLI. For `python app.py`, export variables in your shell or load dotenv at process startup.

## Important honest MVP limits
- The manual flow stores a transaction reference as pending. An admin must independently verify it in the merchant account before approving. No payment is initiated or verified automatically.
- Selcom/AzamPay modules are safe placeholders, not live integrations. API keys alone do not enable payment processing.
- Canvas export checks the server entitlement before removing the watermark. A paid export can be downloaded only after an admin approves the matching payment. The app does not treat a submitted payment reference as proof.
- Photo maker supports photo, text, frame, filter and stickers; background/layout/template selection is a compact starter, not a full design editor.
- Premium click events are counted, but a statistics dashboard and premium no-watermark rendering still need implementation.
- The free Flask/SQLite deployment is suitable for a small MVP. Back up the database. SQLite is not ideal for multi-instance scaling.
- Use HTTPS in production and set COOKIE_SECURE=1. Do not commit `.env` or the SQLite database.

## Admin password
The admin password is supplied through `ADMIN_PASSWORD`; at startup the app hashes it with Werkzeug and stores only that hash in the `admin_config` table. Plaintext is never stored. User passwords are also hashed with Werkzeug. To set/change it, set `ADMIN_PASSWORD` in the hosting environment and restart the web app.

## PWA icons
Create two square PNG files (192x192 and 512x512) with a simple neon StatusKali mark, and place them at `static/icons/icon-192.png` and `static/icons/icon-512.png`. The manifest references those paths. The app works without icons, but install prompts may be limited until both exist.
