"""
notifier.py -- Send messages to Telegram via Bot API.

Supports a custom API base URL (e.g. a reverse proxy) via TELEGRAM_API_BASE.
"""
import os
import html
import requests
from loguru import logger
from dotenv import load_dotenv

load_dotenv()

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")
TELEGRAM_API_BASE = os.getenv("TELEGRAM_API_BASE", "https://api.telegram.org").rstrip("/")


def is_configured() -> bool:
    """True if both bot token and chat id are present in .env."""
    return bool(TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID)


def send_message(text: str, parse_mode: str = "HTML") -> bool:
    """Send one message. Returns True on success."""
    if not is_configured():
        logger.error("Missing TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID in .env")
        return False

    url = f"{TELEGRAM_API_BASE}/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": TELEGRAM_CHAT_ID,
        "text": text,
        "parse_mode": parse_mode,
        "disable_web_page_preview": True,
    }
    try:
        r = requests.post(url, json=payload, timeout=15)
        r.raise_for_status()
        return True
    except Exception as e:
        logger.error(f"Telegram send failed: {e}")
        return False


def format_analysis(a: dict) -> str:
    """Format one analysis dict into a Telegram HTML message."""
    emoji = {"bullish": "🟢", "bearish": "🔴", "neutral": "⚪"}.get(a.get("signal", ""), "⚪")
    msg = html.escape(a.get("message_fa", ""))
    reasoning = html.escape(a.get("reasoning", ""))
    symbol = html.escape(a.get("symbol", ""))
    tf = html.escape(a.get("timeframe", ""))
    conf = a.get("confidence", 0.0)

    return (
        f"{emoji} <b>{symbol}</b> ({tf})\n"
        f"Signal: <b>{a.get('signal', '?')}</b> | Confidence: {conf:.0%}\n\n"
        f"{msg}\n\n"
        f"<i>{reasoning}</i>"
    )


if __name__ == "__main__":
    if not is_configured():
        print("Telegram not configured (missing TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID).")
    else:
        ok = send_message("Test message: notifier.py works!")
        print("sent:", ok)