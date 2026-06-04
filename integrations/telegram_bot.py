"""Telegram ingestion adapter: chat photo in, agent decision out."""

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Optional

from boilerplate.config import Settings


CAPTION_HELP = (
    "Send a receipt photo with caption: order-123 207\n"
    "You can also use: /pay order-123 207"
)


class TelegramBot:
    def __init__(self, settings: Settings, agent) -> None:
        self.settings = settings
        self.agent = agent

    def enabled(self) -> bool:
        return bool(self.settings.telegram_bot_token)

    def handle_update(self, update: dict[str, Any]) -> dict[str, Any]:
        if not self.enabled():
            return {"ok": False, "reason": "telegram bot token not configured"}

        message = update.get("message") or update.get("edited_message") or {}
        chat_id = message.get("chat", {}).get("id")
        if not chat_id:
            return {"ok": True, "reason": "ignored update without chat"}

        photo = message.get("photo") or []
        caption = message.get("caption") or message.get("text") or ""
        parsed = parse_caption(caption)

        if not photo:
            self.send_message(chat_id, CAPTION_HELP)
            return {"ok": True, "reason": "asked_for_photo"}

        if not parsed:
            self.send_message(chat_id, CAPTION_HELP)
            return {"ok": True, "reason": "asked_for_caption"}

        image_bytes, filename = self.download_largest_photo(photo)
        result = self.agent.process(
            image_bytes=image_bytes,
            filename=filename,
            expected_amount=parsed["expected_amount"],
            order_id=parsed["order_id"],
        )
        self.send_message(chat_id, format_agent_reply(result))
        return {
            "ok": True,
            "decision": result["decision"],
            "order_id": parsed["order_id"],
        }

    def set_webhook(self, public_base_url: str) -> dict[str, Any]:
        if not self.enabled():
            return {"ok": False, "reason": "telegram bot token not configured"}

        webhook_url = public_base_url.rstrip("/") + "/telegram/webhook"
        payload = {"url": webhook_url}
        if self.settings.telegram_webhook_secret:
            payload["secret_token"] = self.settings.telegram_webhook_secret
        return self._telegram_api("setWebhook", payload)

    def download_largest_photo(self, photo_sizes: list[dict[str, Any]]) -> tuple[bytes, str]:
        largest = max(photo_sizes, key=lambda item: item.get("file_size", 0))
        file_info = self._telegram_api("getFile", {"file_id": largest["file_id"]})
        file_path = file_info["result"]["file_path"]
        url = (
            f"https://api.telegram.org/file/bot{self.settings.telegram_bot_token}/"
            f"{file_path}"
        )
        with urllib.request.urlopen(url, timeout=30) as response:
            return response.read(), file_path.rsplit("/", 1)[-1]

    def send_message(self, chat_id: int, text: str) -> dict[str, Any]:
        return self._telegram_api(
            "sendMessage",
            {
                "chat_id": chat_id,
                "text": text,
                "parse_mode": "HTML",
                "disable_web_page_preview": True,
            },
        )

    def _telegram_api(self, method: str, payload: dict[str, Any]) -> dict[str, Any]:
        url = f"https://api.telegram.org/bot{self.settings.telegram_bot_token}/{method}"
        data = urllib.parse.urlencode(payload).encode("utf-8")
        request = urllib.request.Request(url, data=data, method="POST")
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as error:
            body = error.read().decode("utf-8", errors="replace")
            return {"ok": False, "error": body}


def parse_caption(caption: str) -> Optional[dict[str, Any]]:
    cleaned = caption.strip()
    if cleaned.startswith("/pay"):
        cleaned = cleaned.removeprefix("/pay").strip()

    match = re.search(
        r"(?P<order>[A-Za-z0-9][A-Za-z0-9_-]{1,})\s+(?:php|p|₱)?\s*(?P<amount>[0-9,]+(?:\.\d{1,2})?)",
        cleaned,
        flags=re.IGNORECASE,
    )
    if not match:
        return None
    return {
        "order_id": match.group("order"),
        "expected_amount": float(match.group("amount").replace(",", "")),
    }


def format_agent_reply(result: dict[str, Any]) -> str:
    fields = result.get("extracted_fields", {})
    trace = "\n".join(result.get("decision_trace", [])[-4:])
    return (
        f"<b>{result['decision'].replace('_', ' ').title()}</b>\n"
        f"{result['reply_message']}\n\n"
        f"Ref: {fields.get('reference_number', '') or 'not read'}\n"
        f"Amount: {fields.get('amount', '') or 'not read'}\n"
        f"Source: {fields.get('source', '') or 'not read'}\n\n"
        f"<pre>{trace}</pre>"
    )
