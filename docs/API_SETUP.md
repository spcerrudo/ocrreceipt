# API Setup Guide

This guide covers the external services used by the receipt agent: Amazon Bedrock, Google Sheets, Gemini placeholders, and Telegram ingestion.

The main README explains how the project works. This file explains where to find the knobs and credentials.

## Amazon Bedrock

The current Bedrock config uses Claude Sonnet 4.5 through an inference profile:

```text
LLM_PROVIDER=bedrock
LLM_MODEL=us.anthropic.claude-sonnet-4-5-20250929-v1:0
AWS_REGION=us-east-1
AWS_ACCESS_KEY_ID=
AWS_SECRET_ACCESS_KEY=
AWS_SESSION_TOKEN=
```

If you already configured AWS locally with `aws configure`, you can leave the key fields blank. Otherwise put your AWS credentials in `.env`.

Claude Sonnet 4.5 does not support direct on-demand invocation with this model ID:

```text
anthropic.claude-sonnet-4-5-20250929-v1:0
```

Use an inference profile ID instead:

```text
us.anthropic.claude-sonnet-4-5-20250929-v1:0
global.anthropic.claude-sonnet-4-5-20250929-v1:0
eu.anthropic.claude-sonnet-4-5-20250929-v1:0
```

If Bedrock returns an access error, open the AWS Bedrock console and enable model access for Anthropic Claude Sonnet 4.5.

## Google Sheets

The app writes to the spreadsheet configured in `.env`:

```text
MEMORY_MODE=google_sheets
GOOGLE_SHEET_ID=your_google_sheet_id
GOOGLE_SHEET_WORKSHEET=Payments
GOOGLE_SERVICE_ACCOUNT_JSON=service.json
```

Open the sheet with:

```text
https://docs.google.com/spreadsheets/d/YOUR_GOOGLE_SHEET_ID/edit
```

The worksheet/tab is whatever `GOOGLE_SHEET_WORKSHEET` says. In the current examples, that tab is `Payments`.

Expected columns are defined in `sheets/schema.py`:

```text
logged_at
order_id
status
reason
reference_number
amount
sender_name
timestamp
source
```

The app creates the worksheet if missing and creates or repairs the header row.

## Google Cloud Credential Map

Use Google Cloud Console to create the credential file. The useful places are:

```text
Google Cloud Console
  -> project selector, top bar
  -> APIs & Services
  -> IAM & Admin
```

The project selector chooses the Google Cloud project that owns the API credentials. Your spreadsheet can still live in normal Google Drive.

`APIs & Services -> Library` is where you enable the Google Sheets API.

`IAM & Admin -> Service Accounts` is where you create the service account. Think of it as the robot Google user that this app logs in as. Open the service account, go to **Keys**, create a JSON key, and save it as the path in `GOOGLE_SERVICE_ACCOUNT_JSON`.

The JSON key must contain fields like:

```text
client_email
private_key
token_uri
```

Open the Google Sheet, click **Share**, and share it with the service account `client_email`. Give editor access if the app should append rows.

If `/health` shows `MalformedError` with missing `token_uri` or `client_email`, the file is not a service account key.

## Gemini Credentials

Gemini provider fields are already represented in config, but `providers/google_provider.py` is still a teaching placeholder.

For Gemini API-key style access:

```text
LLM_PROVIDER=gemini
LLM_MODEL=gemini-1.5-pro
GOOGLE_API_KEY=your_gemini_api_key
```

For Google Cloud service-account style access:

```text
GOOGLE_APPLICATION_CREDENTIALS=credentials/google-service-account.json
GOOGLE_CLOUD_PROJECT=your_google_cloud_project_id
GOOGLE_CLOUD_LOCATION=us-central1
```

Use Google Cloud Console:

```text
Google Cloud Console
  -> project selector
  -> APIs & Services
  -> IAM & Admin
```

Enable the Gemini API or Vertex AI API depending on the SDK path you implement.

## Telegram Ingestion

Telegram is the simplest chat ingestion path in this repo. A cashier sends a receipt photo to a bot with a caption containing the order ID and expected amount. The bot downloads the image bytes from Telegram, passes them directly to the agent, and replies in chat. No local file saving step is needed.

### What The Webhook Is

Your FastAPI app normally runs on your machine at:

```text
http://127.0.0.1:8000
```

Telegram cannot call that address because it is private to your computer. A webhook needs a public HTTPS URL. For local development, a tunnel tool such as ngrok gives your local app a temporary public address:

```text
Telegram -> https://YOUR-NGROK-URL -> http://127.0.0.1:8000
```

The Telegram webhook endpoint in this app is:

```text
/telegram/webhook
```

So the public webhook URL Telegram will call becomes:

```text
https://YOUR-NGROK-URL/telegram/webhook
```

You do not paste that full URL into `.env`. The app registers it for you through `/telegram/set-webhook`.

### Bot Token And Secret

Add this to `.env`:

```text
TELEGRAM_BOT_TOKEN=your_botfather_token
TELEGRAM_WEBHOOK_SECRET=any_random_secret_string
```

Create the bot in Telegram through `@BotFather`. Use `/newbot`; BotFather gives you the token for `TELEGRAM_BOT_TOKEN`.

`TELEGRAM_WEBHOOK_SECRET` is not from Telegram. You invent it. It can be any random string:

```text
TELEGRAM_WEBHOOK_SECRET=receipt-demo-2026-secret
```

When this app registers the webhook, it gives that secret to Telegram. After that, Telegram includes it in the `X-Telegram-Bot-Api-Secret-Token` header whenever it calls `/telegram/webhook`. The app checks that header before processing the update.

If you leave `TELEGRAM_WEBHOOK_SECRET` blank, the webhook still works, but the app will not verify that Telegram sent the request.

### Local Demo With Ngrok

Start FastAPI:

```bash
uvicorn main:app --reload
```

In another terminal, expose port `8000`:

```bash
ngrok http 8000
```

Ngrok prints a public HTTPS URL, usually shaped like:

```text
https://abc123.ngrok-free.app
```

Use that as `public_base_url` when calling the app's webhook registration helper:

```text
http://127.0.0.1:8000/telegram/set-webhook?public_base_url=https://abc123.ngrok-free.app
```

That helper calls Telegram's `setWebhook` API and registers:

```text
https://abc123.ngrok-free.app/telegram/webhook
```

If it worked, the response should contain `"ok": true`.

Confirm the app sees Telegram as enabled through:

```text
http://127.0.0.1:8000/health
```

Look for:

```text
"telegram_enabled": true
```

### Chat Format

In Telegram, send a receipt photo with a caption like:

```text
order-123 207
```

or:

```text
/pay order-123 207
```

The first value is `order_id`; the second is `expected_amount`. The bot replies with the decision, extracted reference number, amount, source, and the last few decision trace lines.

