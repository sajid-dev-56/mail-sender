# Gmail Auto-Responder (WhatsApp Ready)

This app builds a local dashboard to review and approve replies for Gmail. WhatsApp Cloud API is scaffolded but disabled until you add Business credentials.

## Quick start
1. Create a Python venv and install dependencies.
2. Copy `.env.example` to `.env` and fill values.
3. Download Gmail OAuth credentials JSON and place it as `auto_responder/credentials.json`.
4. Run the app: `python app.py`
5. Open `http://127.0.0.1:5000`.

## Gmail API setup (personal Gmail)
1. Go to Google Cloud Console and create a project.
2. Enable **Gmail API**.
3. Configure OAuth consent screen (External is ok).
4. Create OAuth client ID (Desktop app).
5. Download the JSON and save it to `auto_responder/credentials.json`.

When Gmail polling runs the first time, it will open a browser for OAuth and generate `token.json`.

## Deploy to Render (cloud)
Render is recommended over Vercel for long-running Flask apps.

1. Push this repo to GitHub.
2. Create a new Render **Web Service** from the repo.
3. Set the start command:
	- `cd auto_responder && gunicorn -w 2 -b 0.0.0.0:$PORT "app:create_app()"`
4. Add environment variables:
	- `APP_HOST=0.0.0.0`
	- `GMAIL_POLL_ENABLED=true`
	- `GMAIL_CREDENTIALS_B64` and `GMAIL_TOKEN_B64` (see below)

### Gmail OAuth files in env vars
Render does not keep local files between deploys, so store Gmail files as base64:

```bash
base64 -w 0 auto_responder/credentials.json
base64 -w 0 auto_responder/token.json
```

Copy the outputs into `GMAIL_CREDENTIALS_B64` and `GMAIL_TOKEN_B64` env vars.

## WhatsApp Cloud API (later)
Once you have WhatsApp Business + Meta app:
- Set `WHATSAPP_ENABLED=true` in `.env`.
- Add `WHATSAPP_ACCESS_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_VERIFY_TOKEN`.
- Expose your local server with ngrok/cloudflared for webhook verification.

## Notes
- For safety, polling is disabled by default. Toggle `GMAIL_POLL_ENABLED=true` after OAuth is ready.
- You can trigger manual polling with a POST to `/ingest/gmail`.
- Dashboard auth is optional via `DASHBOARD_USERNAME` and `DASHBOARD_PASSWORD`.
