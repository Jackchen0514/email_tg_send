import base64
import hashlib
import hmac
import json
import logging
import re
import time
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse

from config import settings

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Service started. Listening for Resend webhooks.")
    yield
    logger.info("Service stopped.")


app = FastAPI(title="Email→Telegram Notification", lifespan=lifespan)


# ---------- Resend ----------

def verify_resend_signature(payload: bytes, headers: dict) -> bool:
    """Verify Resend webhook signature (svix-based)."""
    if not settings.RESEND_WEBHOOK_SECRET:
        logger.warning("RESEND_WEBHOOK_SECRET not set, skipping signature verification")
        return True

    svix_id = headers.get("svix-id", "")
    svix_timestamp = headers.get("svix-timestamp", "")
    svix_signature = headers.get("svix-signature", "")

    if not all([svix_id, svix_timestamp, svix_signature]):
        return False

    # Reject messages older than 5 minutes
    try:
        ts = int(svix_timestamp)
        if abs(time.time() - ts) > 300:
            logger.warning("Webhook timestamp too old")
            return False
    except ValueError:
        return False

    signed_content = f"{svix_id}.{svix_timestamp}.{payload.decode()}"
    secret = settings.RESEND_WEBHOOK_SECRET
    # Secret may be prefixed with "whsec_"
    if secret.startswith("whsec_"):
        secret_bytes = base64.b64decode(secret[6:])
    else:
        secret_bytes = secret.encode()

    expected = hmac.new(secret_bytes, signed_content.encode(), hashlib.sha256).digest()
    expected_b64 = base64.b64encode(expected).decode()

    # svix-signature may contain multiple sigs: "v1,<base64> v1,<base64>"
    for sig in svix_signature.split(" "):
        parts = sig.split(",", 1)
        if len(parts) == 2 and hmac.compare_digest(parts[1], expected_b64):
            return True
    return False


async def fetch_received_email(email_id: str) -> dict:
    """Fetch full received email (including body) from Resend Receiving Email API."""
    url = f"https://api.resend.com/emails/receiving/{email_id}"
    headers = {"Authorization": f"Bearer {settings.RESEND_API_KEY}"}
    async with httpx.AsyncClient(timeout=15) as client:
        resp = await client.get(url, headers=headers)
        resp.raise_for_status()
        return resp.json()


# ---------- Telegram ----------

def format_telegram_message(email: dict) -> str:
    """Format email data into a Telegram message (MarkdownV2 escaped)."""
    def esc(text: str) -> str:
        """Escape special chars for Telegram MarkdownV2."""
        for ch in r"\_*[]()~`>#+-=|{}.!":
            text = text.replace(ch, f"\\{ch}")
        return text

    from_addr = esc(email.get("from", "unknown"))
    to_list = ", ".join(esc(t) for t in (email.get("to") or []))
    subject = esc(email.get("subject") or "(no subject)")

    body = email.get("text") or ""
    if not body and email.get("html"):
        body = re.sub(r"<[^>]+>", "", email.get("html", ""))
    body = body.strip()
    if len(body) > 3000:
        body = body[:3000] + "\n…（内容已截断）"
    body = esc(body) if body else "_（正文为空）_"

    msg = (
        f"📧 *新邮件通知*\n\n"
        f"*发件人：* {from_addr}\n"
        f"*收件人：* {to_list}\n"
        f"*主题：* {subject}\n\n"
        f"{body}"
    )
    return msg


async def send_telegram(text: str) -> None:
    """Send message to all configured Telegram chat IDs."""
    url = f"https://api.telegram.org/bot{settings.TG_BOT_TOKEN}/sendMessage"
    async with httpx.AsyncClient(timeout=15) as client:
        for chat_id in settings.TG_CHAT_IDS:
            payload = {
                "chat_id": chat_id,
                "text": text,
                "parse_mode": "MarkdownV2",
            }
            try:
                resp = await client.post(url, json=payload)
                if not resp.is_success:
                    logger.error("Telegram send failed for chat_id=%s: %s", chat_id, resp.text)
                else:
                    logger.info("Message sent to chat_id=%s", chat_id)
            except Exception as e:
                logger.error("Telegram error for chat_id=%s: %s", chat_id, e)


# ---------- Webhook endpoint ----------

@app.post("/webhook")
async def webhook(request: Request):
    body = await request.body()

    # Signature verification
    if not verify_resend_signature(body, dict(request.headers)):
        raise HTTPException(status_code=401, detail="Invalid signature")

    try:
        data = json.loads(body)
    except json.JSONDecodeError:
        raise HTTPException(status_code=400, detail="Invalid JSON")

    event_type = data.get("type")
    logger.info("Received event: %s", event_type)

    if event_type != "email.received":
        # Acknowledge other events without processing
        return JSONResponse({"status": "ignored", "type": event_type})

    email_id = data.get("data", {}).get("email_id")
    if not email_id:
        raise HTTPException(status_code=400, detail="Missing email_id")

    try:
        email = await fetch_received_email(email_id)
    except httpx.HTTPStatusError as e:
        logger.error("Failed to fetch received email %s: %s", email_id, e)
        raise HTTPException(status_code=502, detail="Failed to fetch email from Resend")

    logger.info("Processing email from=%s subject=%s", email.get("from"), email.get("subject"))
    text = format_telegram_message(email)
    await send_telegram(text)

    return JSONResponse({"status": "ok"})


@app.get("/health")
async def health():
    return {"status": "ok"}
