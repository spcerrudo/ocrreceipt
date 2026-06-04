"""FastAPI endpoints only; business logic lives in the named folders."""

from fastapi import FastAPI, File, Form, Header, Query, Request, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from typing import Optional

from agent.receipt_agent import ReceiptAgent
from boilerplate.config import get_settings
from boilerplate.logging_config import configure_logging
from integrations.telegram_bot import TelegramBot
from ocr.extractor import ReceiptExtractor
from providers.factory import create_provider
from sheets.client import SheetsClient

configure_logging()

app = FastAPI(title="Explainable Philippine Receipt Agent")
provider = create_provider()
sheets_client = SheetsClient()
extractor = ReceiptExtractor(provider)
agent = ReceiptAgent(extractor, provider, sheets_client)
telegram_bot = TelegramBot(get_settings(), agent)

app.mount("/web", StaticFiles(directory="web"), name="web")
app.mount("/samples", StaticFiles(directory="samples"), name="samples")


@app.get("/")
def gui():
    return FileResponse("web/index.html")


@app.post("/process")
async def process_receipt(
    image: UploadFile = File(...),
    expected_amount: float = Form(...),
    order_id: str = Form(...),
):
    image_bytes = await image.read()
    return agent.process(
        image_bytes=image_bytes,
        filename=image.filename or "receipt.jpg",
        expected_amount=expected_amount,
        order_id=order_id,
    )


@app.post("/ocr-preview")
async def ocr_preview(image: UploadFile = File(...)):
    image_bytes = await image.read()
    return extractor.preview_text(
        image_bytes=image_bytes,
        filename=image.filename or "receipt.jpg",
    )


@app.get("/summary")
def summary():
    return sheets_client.summary_today()


@app.get("/health")
def health():
    settings = get_settings()
    return {
        "provider": provider.transparency(),
        "sheets_connectivity_status": sheets_client.connectivity_status(),
        "modes": {
            **extractor.mode_status(),
            "memory_mode": settings.memory_mode,
            "decision_mode": settings.decision_mode,
            "decision_mode_note": "rules engine; llm mode is configured but not implemented"
            if settings.decision_mode == "llm"
            else "deterministic validation rules",
        },
        "integrations": {
            "telegram_enabled": telegram_bot.enabled(),
        },
    }


@app.post("/telegram/webhook")
async def telegram_webhook(
    request: Request,
    x_telegram_bot_api_secret_token: Optional[str] = Header(default=None),
):
    settings = get_settings()
    if (
        settings.telegram_webhook_secret
        and x_telegram_bot_api_secret_token != settings.telegram_webhook_secret
    ):
        return {"ok": False, "reason": "invalid telegram secret"}
    update = await request.json()
    return telegram_bot.handle_update(update)


@app.get("/telegram/webhook")
def telegram_webhook_help():
    return {
        "ok": True,
        "message": "This endpoint is for Telegram POST webhook updates, not browser access.",
        "next_step": "Register the webhook through /telegram/set-webhook?public_base_url=https://YOUR-PUBLIC-HTTPS-URL",
    }


@app.get("/telegram/set-webhook")
def telegram_set_webhook(public_base_url: Optional[str] = Query(default=None)):
    if not public_base_url:
        return {
            "ok": False,
            "message": "Missing public_base_url.",
            "example": "http://127.0.0.1:8000/telegram/set-webhook?public_base_url=https://abc123.ngrok-free.app",
            "why": "Telegram needs a public HTTPS URL that forwards to this FastAPI app.",
        }
    return telegram_bot.set_webhook(public_base_url)
